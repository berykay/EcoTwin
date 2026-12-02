"""Dashboard read API against a real PostgreSQL (the compose database on localhost:5433).

A step written by TwinService is read back through the endpoints. The test
creates its own run and deletes it afterwards; it is skipped when no migrated
database is reachable (DATABASE_URL), so it never blocks a machine without Docker.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "simulator"))

from messaging import messages as sim  # noqa: E402
from messaging.messages import ActuatorReport, MessageIds, RoomFrame, StepFrame  # noqa: E402

T0 = datetime.fromisoformat("2026-11-09T09:00:00+03:00")


@pytest.fixture(scope="module")
def db():
    from sqlalchemy import text

    from app.db import SessionLocal
    try:
        with SessionLocal() as s:
            s.execute(text("SELECT 1 FROM commands LIMIT 1"))
    except Exception as exc:  # no database, or not migrated
        pytest.skip(f"no migrated PostgreSQL: {exc}")
    return SessionLocal


@pytest.fixture()
def run(db):
    from sqlalchemy import text

    from app.twin.service import TwinService
    from app.twin.store import TwinStore

    class Bus:
        published = []

        def subscribe(self, *_):
            pass

        def publish(self, topic, body):
            self.published.append((topic, body))

    store = TwinStore(db)
    files = store.ensure_scenario("mock-w46", REPO / "data")
    run_id = f"test-views-{datetime.now().strftime('%H%M%S%f')}"
    store.create_run(run_id, f"r-{run_id}", files, "twin", 600)
    class Occupied:      # the floor at 09:00 counts as occupied, as an estimate would say
        def estimate_step(self, run_id, scenario_id, step):
            return [{"room_id": "classroom-1", "occupancy_state": "occupied"}]

    service = TwinService(Bus(), store, REPO / "data", Occupied(), occupancy_async=False)
    service._activate(run_id, "mock-w46", 600)
    yield run_id, service
    with db() as s:
        s.execute(text("DELETE FROM runs WHERE id = :r"), {"r": run_id})
        s.commit()


def feed_step(service, run_id, ids, step, co2, window="closed", vent="standby", last_vent=None):
    room = "classroom-1"
    frame = RoomFrame(room,
                      ((f"{room}.th", "temperature_c", 21.4), (f"{room}.th", "relative_humidity_pct", 41.8),
                       (f"{room}.aq", "co2_ppm", co2), (f"{room}.aq", "pm25_ugm3", 7.3)),
                      (ActuatorReport(f"{room}.ac", "on", 22.0, 30),
                       ActuatorReport(f"{room}.vent", vent, None, 5, last_vent),
                       ActuatorReport(f"{room}.purifier", "standby", None, 0)),
                      window)
    for topic, body in sim.build_step(run_id, ids, T0, StepFrame(step, (frame,)), 600):
        service._on_message(topic, json.dumps(body).encode())


def test_floor_history_recommendations_and_energy(db, run):
    from fastapi.testclient import TestClient

    from app.main import app

    run_id, service = run
    ids = MessageIds()
    feed_step(service, run_id, ids, 0, 650)
    feed_step(service, run_id, ids, 1, 1100, window="open")      # ventilation On is decided here
    command = [b for t, b in service.bus.published if "/commands/" in t and b["actuator_id"].endswith(".vent")][0]
    feed_step(service, run_id, ids, 2, 1080, window="open", vent="on", last_vent=command["command_id"])

    app.state.twin = None
    client = TestClient(app)
    floor = client.get("/api/floor", params={"run_id": run_id}).json()
    room = next(r for r in floor["rooms"] if r["room_id"] == "classroom-1")
    assert floor["step"] == 2 and floor["simulated_at"] == "2026-11-09T09:03:00+03:00"
    assert room["co2_ppm"] == 1080 and room["window_state"] == "open" and room["vent_state"] == "on"
    assert room["ac_state"] == "on" and room["ac_setpoint_c"] == 22.0 and room["energy_wh"] == 35
    assert room["data_age_s"] == 0 and room["stale"] is False
    office = next(r for r in floor["rooms"] if r["room_id"] == "office-1")
    assert office["co2_ppm"] is None and office["stale"] is True       # no data for that Room

    history = client.get("/api/floor/rooms/classroom-1/history", params={"run_id": run_id, "minutes": 60}).json()
    assert [r["step"] for r in history["readings"]] == [0, 1, 2]
    assert [r["window_state"] for r in history["readings"]] == ["closed", "open", "open"]
    assert history["readings"][0]["co2_ppm"] == 650

    recs = client.get("/api/recommendations", params={"run_id": run_id}).json()
    [item] = [i for i in recs["items"] if i["actuator_id"] == "classroom-1.vent"]
    assert item["command_id"] == command["command_id"] and item["operating_state"] == "on"
    assert item["confirmed"] is True and item["reason_code"] == "co2_high"
    assert client.get("/api/recommendations", params={"run_id": run_id, "since": recs["next"]}).json()["items"] == []

    energy = client.get("/api/energy", params={"run_id": run_id}).json()
    [day] = energy["days"]
    assert day["day"] == "2026-11-09" and day["total_wh"] == 3 * 35

    assert client.get("/api/floor", params={"run_id": "no-such-run"}).status_code == 404
    assert client.get("/api/floor/rooms/lab-9/history", params={"run_id": run_id}).status_code == 404


def test_a_run_the_simulator_lost_is_closed_by_its_stop(db, run):
    run_id, service = run
    service.store.apply_status(run_id, None, "running", None)
    assert service.store.active_run()[0] == run_id
    assert service.store.apply_status(run_id, None, "rejected", "unknown_run") == "failed"
    assert service.store.active_run() is None or service.store.active_run()[0] != run_id

def test_the_paused_flag_of_a_run_is_kept_in_the_database(db, run):
    run_id, service = run
    store = service.store
    assert store.is_paused(run_id) is False
    store.apply_status(run_id, None, "running", None)
    store.apply_status(run_id, None, "paused", None)
    assert store.is_paused(run_id) is True
    store.apply_status(run_id, None, "running", "resumed")
    assert store.is_paused(run_id) is False
    store.set_paused(run_id, True)
    assert store.is_paused(run_id) is True
    store.apply_status(run_id, None, "finished", None)         
    assert store.is_paused(run_id) is False


def test_alert_cursor_returns_raised_and_cleared_alerts_and_restart_restores_them(db, run):
    from app.twin.views import DashboardViews
    run_id, service = run
    store = service.store
    t1, t2 = T0, T0.replace(minute=30)
    [aid] = store.alert_changes([{"run_id": run_id, "kind": "co2", "severity": "warning", "room_id": "classroom-1",
                                  "sensor_id": None, "actuator_id": None, "message": "m", "raised_at": t1}], [], t1)
    views = DashboardViews(db)
    first = views.alerts(run_id)
    assert [i["alert_id"] for i in first["items"]] == [aid] and first["active"][0]["alert_id"] == aid
    store.alert_changes([], [aid], t2)
    again = views.alerts(run_id, datetime.fromisoformat(first["next"]))
    assert [(i["alert_id"], i["cleared_at"] is not None) for i in again["items"]] == [(aid, True)]
    assert again["active"] == []
    alerts, _ = store.restore_state(run_id)
    assert alerts == []                      # cleared, so nothing to restore


def test_control_inputs_hold_the_office_assignment(run):
    """Predictive control attributes a professor's Card Read Event to his or her office (UR-OC-05)."""
    _, service = run
    offices = service.active.inputs.offices
    assert offices["p-64c8d4"] == "head-office" and offices["p-a9e679"] == "office-1"
    assert len(offices) == 7


def test_quantity_history_marks_the_periods_outside_the_limits(db, run):
    """GET /api/rooms/{room_id}/history (UR-UX-04, use case II; SDD Table 19)."""
    from fastapi.testclient import TestClient

    from app.main import app

    run_id, service = run
    ids = MessageIds()
    for step, co2 in enumerate((650, 1100, 1080, 700)):
        feed_step(service, run_id, ids, step, co2, window="open" if step in (1, 2) else "closed",
                  vent="on" if step == 2 else "standby")

    app.state.twin = None
    client = TestClient(app)
    url = "/api/rooms/classroom-1/history"
    body = client.get(url, params={"run_id": run_id, "quantity": "co2_ppm"}).json()
    end = lambda step: f"2026-11-09T09:{step + 1:02d}:00+03:00"      # a sample carries the end of its step
    assert body["available"] == {"from": "2026-11-09T09:00:00+03:00", "to": end(3)}
    assert body["from"] == body["available"]["from"] and body["to"] == end(3)   # defaults: the whole run
    assert body["limits"] == {"kind": "air_quality", "low": None, "high": body["limits"]["high"]}
    assert body["limits"]["high"] == 1000                                 # the run's settings (default)
    assert [p["value"] for p in body["points"]] == [650, 1100, 1080, 700] and body["bucket_minutes"] == 1
    assert body["outside"] == [{"from": end(0), "to": end(2), "minutes": 2, "side": "above", "extreme": 1100}]
    assert body["outside_minutes"] == 2 and body["minutes_with_data"] == 4
    assert body["states"]["ac"] == [{"from": "2026-11-09T09:00:00+03:00", "to": end(3)}]
    assert body["states"]["vent"] == [{"from": end(1), "to": end(2)}]
    assert body["states"]["purifier"] == []
    assert body["states"]["window"] == [{"from": end(0), "to": end(2)}]       # open during steps 1 and 2

    temp = client.get(url, params={"run_id": run_id, "quantity": "temperature_c"}).json()
    assert temp["limits"]["kind"] == "comfort_band" and temp["outside"] == []      # 21.4 C in 20-24 C
    humidity = client.get(url, params={"run_id": run_id, "quantity": "relative_humidity_pct"}).json()
    assert humidity["limits"] is None and humidity["outside"] == []

    frame = client.get(url, params={"run_id": run_id, "quantity": "co2_ppm",
                                    "from": "2026-11-09T09:01:00+03:00", "to": "2026-11-09T09:02"}).json()
    assert [p["value"] for p in frame["points"]] == [1100]               # no offset: the floor's time
    later = client.get(url, params={"run_id": run_id, "quantity": "co2_ppm", "from": "2026-11-10T09:00:00+03:00",
                                    "to": "2026-11-10T10:00:00+03:00"}).json()
    assert later["points"] == [] and later["minutes_with_data"] == 0     # use case II 4B: no data there
    last = client.get(url, params={"run_id": run_id, "quantity": "co2_ppm", "minutes": 2}).json()
    assert (last["from"], last["to"]) == (end(1), end(3)) and [p["value"] for p in last["points"]] == [1080, 700]
    assert client.get(url, params={"run_id": run_id, "quantity": "co2_ppm", "minutes": 2,
                                   "from": end(0)}).status_code == 422

    assert client.get(url, params={"run_id": run_id, "quantity": "lux"}).status_code == 422
    assert client.get(url, params={"run_id": run_id, "quantity": "co2_ppm", "from": end(2), "to": end(1)}).status_code == 422
    assert client.get("/api/rooms/lab-9/history", params={"run_id": run_id, "quantity": "co2_ppm"}).status_code == 404
    assert client.get(url, params={"run_id": "no-such-run", "quantity": "co2_ppm"}).status_code == 404


def test_alerts_report_the_anomaly_actuator_and_the_cause_of_a_sensor_alert(db, run):
    """UR-PM-07 and UR-PM-08 through GET /api/alerts, and back after a restart."""
    from app.twin.alerts import AlertManager, Condition, key_of
    from app.twin.views import DashboardViews

    run_id, service = run
    store = service.store
    raised = [Condition("anomaly", "classroom-1", None, "classroom-1.ac On in an unoccupied room", "classroom-1.ac"),
              Condition("stuck", "classroom-1", "classroom-1.aq",
                        "co2_ppm of classroom-1.aq unchanged for 30 min in an occupied room (812)"),
              Condition("sensor", "classroom-1", "classroom-1.th", "No reading from classroom-1.th for 180 s")]
    ids = store.alert_changes(AlertManager().rows(run_id, T0, raised), [], T0)
    items = {i["alert_id"]: i for i in DashboardViews(db).alerts(run_id)["active"]}
    assert [(items[i]["kind"], items[i]["code"], items[i]["actuator_id"], items[i]["sensor_id"]) for i in ids] == [
        ("anomaly", "anomaly", "classroom-1.ac", None),
        ("sensor", "sensor_stuck", None, "classroom-1.aq"),
        ("sensor", "sensor_silent", None, "classroom-1.th")]
    alerts, _ = store.restore_state(run_id)
    assert {key_of(*a[1:]): a[0] for a in alerts} == {c.key: i for c, i in zip(raised, ids)}


def test_run_metrics_are_computed_from_the_tables_and_served(db, run):
    """ReportingEvaluation's store queries (UR-PM-01..03) and GET /api/runs/{run_id}/metrics."""
    from datetime import timedelta

    from fastapi.testclient import TestClient

    from app.main import app
    from app.services.occupancy import OccupancyRepository
    from app.twin.control import RoomLimits

    run_id, service = run
    ids = MessageIds()
    feed_step(service, run_id, ids, 0, 650)                  # 09:00-09:01, 21.4 C
    feed_step(service, run_id, ids, 1, 1300)                 # CO2 above the 1000 ppm limit
    feed_step(service, run_id, ids, 2, 900)
    OccupancyRepository(db).write_estimates(run_id, 1, [
        {"room_id": "classroom-1", "simulated_at": (T0 + timedelta(minutes=2)).isoformat(), "headcount": 5,
         "occupancy_state": "occupied", "forecast": [5] * 60}])
    store = service.store
    day = T0.replace(hour=0)
    energy = store.daily_energy(run_id, day, day + timedelta(days=1))
    assert round(energy["classroom-1"] * 1000) == 3 * 35                 # 30 + 5 + 0 Wh per step
    week = day - timedelta(days=day.weekday())
    compliance = store.weekly_compliance(run_id, week, week + timedelta(days=7), {"classroom-1": RoomLimits()})
    # the estimate made at the end of step 1 (09:02) holds for steps 1 and 2; step 1 breaks the CO2 limit
    assert compliance["classroom-1"] == (2, 1.0, 0.5)
    assert compliance["office-1"] == (0, None, None)

    service.reporting.run_ended(run_id)
    app.state.twin = None
    client = TestClient(app)
    body = client.get(f"/api/runs/{run_id}/metrics").json()
    kinds = {(r["period_kind"], r["room_id"]): r for r in body["items"]}
    assert kinds[("day", "classroom-1")]["energy_kwh"] == 0.105 and kinds[("day", "classroom-1")]["source"] == "twin"
    assert kinds[("week", "classroom-1")]["comfort_compliance"] == 1.0
    assert client.get("/api/runs/no-such-run/metrics").status_code == 404
