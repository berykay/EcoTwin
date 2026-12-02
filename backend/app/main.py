import logging
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi import Path as PathParam
from fastapi.responses import JSONResponse

from app import auth
from app.auth import User

from app.config import (
    MQTT_HOST,
    MQTT_PORT,
    OCCUPANCY_ENABLED,
    OCCUPANCY_LOOP,
    SCENARIO_DATA_DIR,
    TWIN_CLOCK_MARGIN_S,
    TWIN_DATA_TIMEOUT_S,
    TWIN_ENABLED,
)
from app.db import check_database
from app.mqtt import check_mqtt
from app.schemas.demo import VentilationRequest
from app.schemas.occupancy import OccupancyResponse
from app.schemas.overrides import OverrideRequest
from app.schemas.runs import FastForwardRequest, RunStartRequest
from app.schemas.session import SessionRequest
from app.schemas.settings import SettingsBody
from app.schemas.simulation import ForecastRequest
from app.services import twin_model
from app.services.demo import BrokerUnavailable, DemoService
from app.services.occupancy import OccupancyRepository, load_predictor, start_occupancy_loop
from app.twin import compare as evaluation
from app.twin.bus import MqttBus
from app.twin.reporting import ReportingEvaluation
from app.twin.scenario import ScenarioNotFound
from app.twin.service import OverrideRejected, ProcessOccupancyRunner, RunConflict, Timeouts, TwinService
from app.twin.store import TwinStore, UnknownRoom
from app.twin.views import FLOOR_TZ, DashboardViews, NoRun, iso

log = logging.getLogger(__name__)


def start_twin() -> TwinService:
    """Follow simulator-v1 runs: ingest, lockstep, occupancy and control (app/twin)."""
    runner = None
    if OCCUPANCY_ENABLED:
        try:
            load_predictor()       # fail here, not in the estimator process, if ml/ or the model is missing
            runner = ProcessOccupancyRunner()
        except Exception as exc:  # missing ml package or model artifact
            log.warning("Occupancy estimator disabled: %s", exc)
    bus = MqttBus(MQTT_HOST, MQTT_PORT)
    service = TwinService(bus, TwinStore(), Path(SCENARIO_DATA_DIR), None,
                          Timeouts(data_s=TWIN_DATA_TIMEOUT_S, clock_margin_s=TWIN_CLOCK_MARGIN_S),
                          occupancy_runner=runner)
    service.start()
    bus.start()
    return service


@asynccontextmanager
async def lifespan(app: FastAPI):
    service = DemoService()
    app.state.demo_service = service
    service.start()
    app.state.twin = start_twin() if TWIN_ENABLED else None
    app.state.occupancy_loop = start_occupancy_loop() if OCCUPANCY_ENABLED and OCCUPANCY_LOOP else None
    try:
        yield
    finally:
        if app.state.occupancy_loop is not None:
            app.state.occupancy_loop.stop()
        if app.state.twin is not None:
            app.state.twin.stop()
            app.state.twin.bus.stop()
        service.stop()


app = FastAPI(title="EcoTwin Backend", version="0.2.0", lifespan=lifespan)
Operator = Depends(auth.require("operator"))
Occupant = Depends(auth.require("occupant"))

@app.get("/api/health")
def health():
    return {"status": "ok", "service": "ecotwin-backend"}


@app.get("/api/health/ready")
def readiness():
    database_ok = check_database()
    mqtt_ok = check_mqtt()
    status = "ok" if database_ok and mqtt_ok else "degraded"
    body = {
        "status": status,
        "database": "ok" if database_ok else "unavailable",
        "mqtt": "ok" if mqtt_ok else "unavailable",
    }
    return JSONResponse(body, status_code=200 if status == "ok" else 503)


@app.get("/api/demo/room")
def demo_room(request: Request):
    try:
        return request.app.state.demo_service.snapshot()
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Demo telemetry database unavailable") from exc


@app.post("/api/demo/ventilation", status_code=202)
def set_ventilation(body: VentilationRequest, request: Request, _user: User = Operator):
    try:
        command_id = request.app.state.demo_service.publish_ventilation(body.enabled)
    except BrokerUnavailable as exc:
        raise HTTPException(status_code=503, detail="MQTT broker unavailable") from exc
    return {"command_id": command_id, "status": "published", "enabled": body.enabled}


@app.get("/api/occupancy", response_model=OccupancyResponse)
def occupancy(request: Request, run_id: str | None = Query(default=None, max_length=128)):
    """Latest Headcount, Occupancy State and 60 min forecast of every Room of a run.

    Without ``run_id`` the most recently started active run is used. The rows are
    the OccupancyEstimator's output in ``occupancy_estimates`` (SDD Table 8).
    """
    repository = getattr(request.app.state, "occupancy_repository", None) or OccupancyRepository()
    try:
        run = run_id or repository.latest_run()
        rows = repository.latest_estimates(run) if run else []
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Occupancy database unavailable") from exc
    if run is None:
        raise HTTPException(status_code=404, detail="No active run")
    if not rows:
        raise HTTPException(status_code=404, detail=f"No occupancy estimates for run {run!r}")
    try:
        entries = repository.building_entries(run, max(r["made_at"] for r in rows))
    except Exception:
        entries = None
    return {"run_id": run, "rooms": rows, "building_entries_today": entries}


@app.post("/api/session")
def create_session(body: SessionRequest):
    """Sign in (UR-CN-05): a signed token for the demo account, its role and Room."""
    user = auth.authenticate(body.username, body.password)
    if user is None:
        raise HTTPException(status_code=401, detail="Wrong username or password")
    token, expires_at = auth.issue_token(user)
    return {"token": token, "role": user.role, "room_id": user.room_id, "expires_at": expires_at.isoformat()}


def _twin(request: Request) -> TwinService:
    twin = getattr(request.app.state, "twin", None)
    if twin is None:
        raise HTTPException(status_code=503, detail="Twin service is disabled")
    return twin


@app.post("/api/runs", status_code=202)
def start_run(body: RunStartRequest, request: Request, _user: User = Operator):
    """Start a Twin or Baseline Run through IF-06; the Simulator's status follows on /api/runs."""
    twin = _twin(request)
    try:
        return twin.start_run(body.scenario_id, body.run_type, body.speed_up)
    except ScenarioNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RunConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except (KeyError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=f"Invalid scenario files: {exc}") from exc
    except Exception as exc:
        log.exception("could not start a run")
        raise HTTPException(status_code=503, detail="Database or broker unavailable") from exc


@app.post("/api/runs/{run_id}/stop", status_code=202)
def stop_run(run_id: str, request: Request, _user: User = Operator):
    twin = _twin(request)
    run = twin.store.run(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail=f"Unknown run {run_id!r}")
    if run["state"] not in ("requested", "running"):
        raise HTTPException(status_code=409, detail=f"Run {run_id!r} is {run['state']}")
    return twin.stop_run(run_id)


def _followed_run(request: Request, run_id: str) -> TwinService:
    """The twin service, if ``run_id`` is the twin run it follows: 404 for an unknown run, 409 otherwise."""
    twin = _twin(request)
    run = twin.store.run(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail=f"Unknown run {run_id!r}")
    if run["run_type"] != "twin" or twin.active is None or twin.active.run_id != run_id:
        raise HTTPException(status_code=409, detail=f"Run {run_id!r} is not the twin run that is going")
    return twin


def _run_control(call):
    try:
        return call()
    except RunConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.post("/api/runs/{run_id}/pause", status_code=202)
def pause_run(run_id: str, request: Request, _user: User = Operator):
    """Hold the twin run between two steps (IF-06); EcoTwin does not count the wait as a lost connection."""
    twin = _followed_run(request, run_id)
    return _run_control(lambda: twin.pause_run(run_id))


@app.post("/api/runs/{run_id}/resume", status_code=202)
def resume_run(run_id: str, request: Request, _user: User = Operator):
    twin = _followed_run(request, run_id)
    return _run_control(lambda: twin.resume_run(run_id))


@app.post("/api/runs/{run_id}/fast-forward", status_code=202)
def fast_forward_run(run_id: str, body: FastForwardRequest, request: Request, _user: User = Operator):
    """Skip the next ``minutes`` simulated minutes at once; the schedule runs the devices meanwhile."""
    twin = _followed_run(request, run_id)
    return _run_control(lambda: twin.fast_forward(run_id, body.minutes))


@app.get("/api/runs/compare")
def compare_runs(request: Request, twin: str = Query(max_length=128), baseline: str = Query(max_length=128)):
    """A finished Twin Run against a finished Baseline Run of the same scenario, from their
    Evaluation Logs, over the steps both cover and the twin saw (UR-UX-06, IF-12)."""
    store = _store(request)
    try:
        runs = {"twin": store.run(twin), "baseline": store.run(baseline)}
        limits = store.run_limits(twin) if runs["twin"] else {}
        seen = store.seen_steps(twin) if runs["twin"] else set()
    except Exception as exc:
        log.exception("could not read the runs to compare")
        raise HTTPException(status_code=503, detail="Database unavailable") from exc
    for kind, run_id in (("twin", twin), ("baseline", baseline)):
        run = runs[kind]
        if run is None:
            raise HTTPException(status_code=404, detail=f"Unknown run {run_id!r}")
        if run["run_type"] != kind:
            raise HTTPException(status_code=422, detail=f"Run {run_id!r} is a {run['run_type']} run, not a {kind} run")
        if run["state"] != "finished":
            raise HTTPException(status_code=409, detail=f"Run {run_id!r} is {run['state']}, not finished")
    data_dir = Path(SCENARIO_DATA_DIR)
    try:
        logs = [evaluation.read_log(evaluation.log_path(data_dir, run_id)) for run_id in (twin, baseline)]
        return evaluation.compare(logs[0], logs[1], limits, seen)
    except evaluation.LogMissing as exc:
        raise HTTPException(status_code=404, detail=f"No Evaluation Log for {exc}") from exc
    except evaluation.LogInvalid as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/runs/{run_id}/metrics")
def run_metrics(request: Request, run_id: str = PathParam(max_length=128)):
    """The figures ReportingEvaluation kept for a run (run_metrics, UR-PM-01..03): daily energy per
    Room and weekly Comfort and Air Quality Compliance, with their source: ``twin`` (computed during
    the run from EcoTwin's own data) or ``evaluation_log`` (from the Simulator's log, IF-12)."""
    store = _store(request)
    try:
        run = store.run(run_id)
        rows = store.metrics(run_id) if run else []
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Database unavailable") from exc
    if run is None:
        raise HTTPException(status_code=404, detail=f"Unknown run {run_id!r}")
    return {"run_id": run_id, "run_type": run["run_type"], "state": run["state"], "items": rows}


@app.post("/api/runs/{run_id}/evaluation-log", status_code=201)
def import_evaluation_log(request: Request, run_id: str = PathParam(max_length=128), _user: User = Operator):
    """IF-12: import the Evaluation Log of a finished run from data/generated/evaluation-logs/ and
    write its daily energy and weekly compliance (over the Ground-Truth Occupied Minutes, SDD 3.1)
    to run_metrics as source ``evaluation_log``. The log stays on disk; the Simulator writes it
    there (docs/contracts/dashboard-api.md)."""
    store = _store(request)
    try:
        run = store.run(run_id)
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Database unavailable") from exc
    if run is None:
        raise HTTPException(status_code=404, detail=f"Unknown run {run_id!r}")
    if run["state"] != "finished":
        raise HTTPException(status_code=409, detail=f"Run {run_id!r} is {run['state']}, not finished")
    try:
        evaluation_log = evaluation.read_log(evaluation.log_path(Path(SCENARIO_DATA_DIR), run_id))
    except evaluation.LogMissing as exc:
        raise HTTPException(status_code=404, detail=f"No Evaluation Log for {exc}") from exc
    except evaluation.LogInvalid as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if evaluation_log.run_id != run_id or evaluation_log.run_type != run["run_type"]:
        raise HTTPException(status_code=422, detail="The log does not belong to this run")
    rows = ReportingEvaluation.from_evaluation_log(evaluation_log, store.run_limits(run_id))
    try:
        store.write_metrics(rows)
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Database unavailable") from exc
    return {"run_id": run_id, "rows": len(rows), "days": sum(r["period_kind"] == "day" for r in rows),
            "weeks": sum(r["period_kind"] == "week" for r in rows)}


@app.get("/api/runs")
def list_runs(request: Request):
    return {"runs": _twin(request).store.runs()}


def _views(request: Request) -> DashboardViews:
    views = getattr(request.app.state, "views", None)
    if views is None:
        views = request.app.state.views = DashboardViews()
    return views


def _read(call):
    """Run a dashboard query: 404 without a run or Room, 503 when the database is down."""
    try:
        return call()
    except NoRun as exc:
        raise HTTPException(status_code=404, detail=f"No run: {exc}") from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=f"Unknown room {exc}") from exc
    except Exception as exc:
        log.exception("dashboard query failed")
        raise HTTPException(status_code=503, detail="Database unavailable") from exc


RunQuery = Query(default=None, max_length=128, description="defaults to the newest Twin Run")


@app.get("/api/floor")
def floor(request: Request, run_id: str | None = RunQuery):
    """Latest state of every Room: readings, devices, occupancy, Data Age (docs/contracts/dashboard-api.md)."""
    body = _read(lambda: _views(request).floor(run_id))
    twin = getattr(request.app.state, "twin", None)
    body.update(twin.liveness(body["run_id"]) if twin else {"live": False, "degraded": False, "paused": False})
    return body


@app.get("/api/floor/rooms/{room_id}/history")
def room_history(request: Request, room_id: str, minutes: int = Query(default=60, ge=1, le=1440),
                 run_id: str | None = RunQuery):
    return _read(lambda: _views(request).room_history(room_id, minutes, run_id))


HistoryQuantity = Literal["temperature_c", "relative_humidity_pct", "co2_ppm", "pm25_ugm3"]


def _floor_time(value: datetime | None) -> datetime | None:
    """A Simulated Time from a query; one without an offset is the floor's local time."""
    return value.replace(tzinfo=FLOOR_TZ) if value is not None and value.tzinfo is None else value


@app.get("/api/rooms/{room_id}/history")
def quantity_history(request: Request, room_id: str, quantity: HistoryQuantity,
                     from_: datetime | None = Query(default=None, alias="from"), to: datetime | None = None,
                     minutes: int | None = Query(default=None, ge=1, le=20160), run_id: str | None = RunQuery):
    """One Room Quantity over a time frame with the periods outside the Comfort Band or the
    air-quality limit (UR-UX-04, use case II; SDD Table 19). from/to default to the run's data;
    minutes (instead of from) is the last that many minutes."""
    frm, end = _floor_time(from_), _floor_time(to)
    if frm is not None and minutes is not None:
        raise HTTPException(status_code=422, detail="give either 'from' or 'minutes'")
    if frm is not None and end is not None and frm >= end:
        raise HTTPException(status_code=422, detail="'from' must be before 'to'")
    store = _store(request)
    return _read(lambda: _views(request).quantity_history(room_id, quantity, frm, end, run_id, store.run_limits,
                                                          minutes))


@app.get("/api/recommendations")
def recommendations(request: Request, since: int | None = Query(default=None, ge=0),
                    run_id: str | None = RunQuery):
    return _read(lambda: _views(request).recommendations(run_id, since))


@app.get("/api/alerts")
def alerts(request: Request, since: datetime | None = Query(default=None, description="Simulated Time cursor"),
           run_id: str | None = RunQuery):
    return _read(lambda: _views(request).alerts(run_id, since))


@app.get("/api/energy")
def energy(request: Request, run_id: str | None = RunQuery):
    return _read(lambda: _views(request).energy(run_id))


def _override_call(call):
    try:
        return call()
    except OverrideRejected as exc:
        raise HTTPException(status_code=exc.status, detail=exc.detail) from exc
    except Exception as exc:
        log.exception("override request failed")
        raise HTTPException(status_code=503, detail="Database unavailable") from exc


def _override_json(item: dict) -> dict:
    return {**item, **{k: iso(item[k]) for k in ("starts_at", "ends_at", "ended_at", "held_until") if k in item}}


@app.get("/api/overrides")
def list_overrides(request: Request, run_id: str | None = RunQuery,
                   room_id: str | None = Query(default=None, max_length=64)):
    """Overrides of the followed twin run (or ``run_id``), newest first, with their state now."""
    body = _override_call(lambda: _twin(request).list_overrides(run_id, room_id))
    return {"run_id": body["run_id"], "items": [_override_json(i) for i in body["items"]]}


@app.post("/api/overrides", status_code=201)
def create_override(body: OverrideRequest, request: Request, user: User = Occupant):
    """A time-boxed override of a device in the Occupant's own Room (UR-RC-03..05)."""
    twin = _twin(request)
    return _override_json(_override_call(
        lambda: twin.create_override(user, body.actuator_id, body.operating_state, body.setpoint_c)))


@app.delete("/api/overrides/{override_id}", status_code=204)
def delete_override(override_id: int, request: Request, user: User = Occupant):
    twin = _twin(request)
    _override_call(lambda: twin.end_override(user, override_id))


def _store(request: Request) -> TwinStore:
    """The twin's store, or one of our own when the twin service is off (reading settings needs no twin)."""
    twin = getattr(request.app.state, "twin", None)
    if twin is not None:
        return twin.store
    store = getattr(request.app.state, "store", None)
    if store is None:
        store = request.app.state.store = TwinStore()
    return store


@app.get("/api/settings")
def get_settings(request: Request):
    """Control mode, override duration and per-room limits (UR-CT-09, UR-CT-10, UR-RC-03)."""
    return _read(lambda: _store(request).settings())


@app.put("/api/settings")
def put_settings(body: SettingsBody, request: Request, user: User = Operator):
    """Change the settings (Operator only); a running twin uses them from its next step."""
    try:
        saved = _store(request).save_settings(body.model_dump(), auth.user_row(user))
    except UnknownRoom as exc:
        raise HTTPException(status_code=422, detail=f"Unknown room: {exc}") from exc
    except Exception as exc:
        log.exception("could not save the settings")
        raise HTTPException(status_code=503, detail="Database unavailable") from exc
    twin = getattr(request.app.state, "twin", None)
    if twin is not None:
        twin.reload_settings()
    return saved


@app.get("/api/twin/status")
def twin_status(request: Request):
    """Active run, last acknowledged step, Degraded flag and step timing (for checks and the demo)."""
    return _twin(request).status()


@app.get("/api/simulation/defaults")
def simulation_defaults():
    params = twin_model.DEFAULT_PARAMETERS
    inputs = twin_model.DEFAULT_INPUTS
    return {
        "model": twin_model.MODEL_ID,
        "rooms": [twin_model.ROOM_ID],
        "inputs": {
            "people": inputs.people,
            "ventilation_on": inputs.ventilation_on,
            "window_open": inputs.window_open,
            "outdoor_temperature_c": inputs.outdoor_temperature_c,
            "heating_w": inputs.heating_w,
        },
        "bounds": {
            "minutes": [5, 240],
            "people": [0, 40],
            "outdoor_temperature_c": [-20, 45],
            "heating_w": [0, 10000],
            "start_co2_ppm": [350, 5000],
            "start_temperature_c": [-20, 60],
        },
        "parameters": {
            "volume_m3": params.volume_m3,
            "outdoor_co2_ppm": params.outdoor_co2_ppm,
            "infiltration_ach": params.infiltration_ach,
            "fan_ach": params.fan_ach,
            "fan_heat_recovery": params.fan_heat_recovery,
            "window_ach": params.window_ach,
            "co2_per_person_l_s": params.co2_per_person_l_s,
            "sensible_heat_per_person_w": params.sensible_heat_per_person_w,
            "envelope_ua_w_k": params.envelope_ua_w_k,
            "thermal_capacity_j_k": params.thermal_capacity_j_k,
        },
        "limits": {
            "co2_compliance_ppm": int(twin_model.CO2_COMPLIANCE_PPM),
            "co2_alert_ppm": int(twin_model.CO2_ALERT_PPM),
            "comfort_min_c": int(twin_model.COMFORT_MIN_C),
            "comfort_max_c": int(twin_model.COMFORT_MAX_C),
        },
    }


@app.post("/api/simulation/forecast")
def simulation_forecast(body: ForecastRequest):
    result = twin_model.forecast(
        (float(body.start.co2_ppm), float(body.start.temperature_c)),
        body.minutes,
        twin_model.Inputs(
            people=body.baseline.people,
            ventilation_on=body.baseline.ventilation_on,
            window_open=body.baseline.window_open,
            outdoor_temperature_c=float(body.baseline.outdoor_temperature_c),
            heating_w=float(body.baseline.heating_w),
        ),
        [c.model_dump(exclude_unset=True) for c in body.changes],
    )
    return {"model": twin_model.MODEL_ID, "room_id": body.room_id, "minutes": body.minutes, **result}
