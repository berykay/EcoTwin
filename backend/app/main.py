from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse

from app.config import OCCUPANCY_ENABLED
from app.db import check_database
from app.mqtt import check_mqtt
from app.schemas.demo import VentilationRequest
from app.schemas.occupancy import OccupancyResponse
from app.schemas.simulation import ForecastRequest
from app.services import twin_model
from app.services.demo import BrokerUnavailable, DemoService
from app.services.occupancy import OccupancyRepository, start_occupancy_loop


@asynccontextmanager
async def lifespan(app: FastAPI):
    service = DemoService()
    app.state.demo_service = service
    service.start()
    app.state.occupancy_loop = start_occupancy_loop() if OCCUPANCY_ENABLED else None
    try:
        yield
    finally:
        if app.state.occupancy_loop is not None:
            app.state.occupancy_loop.stop()
        service.stop()


app = FastAPI(title="EcoTwin Backend", version="0.2.0", lifespan=lifespan)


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
def set_ventilation(body: VentilationRequest, request: Request):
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
    return {"run_id": run, "rooms": rows}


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
