import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.main import app
from app.schemas.floor import FloorActuators, FloorTelemetry
from app.services.floor import FloorService


def telemetry(**changes):
    body = {
        "schema_version": 1, "run_id": "free-mock-w46", "message_id": "m-0000013",
        "room_id": "classroom-1", "step": 541, "simulated_at": "2026-11-09T09:02:00+03:00",
        "samples": [
            {"sensor_id": "classroom-1.th", "quantity": "temperature_c", "value": 21.4},
            {"sensor_id": "classroom-1.th", "quantity": "relative_humidity_pct", "value": 41.8},
            {"sensor_id": "classroom-1.aq", "quantity": "co2_ppm", "value": 812},
            {"sensor_id": "classroom-1.aq", "quantity": "pm25_ugm3", "value": 7.3},
        ],
    }
    body.update(changes)
    return body


def actuators(**changes):
    body = {
        "schema_version": 1, "run_id": "free-mock-w46", "message_id": "m-0000014",
        "room_id": "classroom-1", "step": 541, "simulated_at": "2026-11-09T09:02:00+03:00",
        "window_state": "closed",
        "actuators": [
            {"actuator_id": "classroom-1.ac", "operating_state": "on", "setpoint_c": 22.0,
             "energy_wh": 31, "last_command_id": None},
            {"actuator_id": "classroom-1.vent", "operating_state": "on", "setpoint_c": None,
             "energy_wh": 5, "last_command_id": None},
        ],
    }
    body.update(changes)
    return body


def message(topic, body, retain=False):
    return SimpleNamespace(topic=topic, payload=json.dumps(body).encode(), retain=retain)


class Store:
    def __init__(self, rows=()):
        self.telemetry, self.actuators, self.rows = [], [], list(rows)

    def save_telemetry(self, msg):
        self.telemetry.append(msg)

    def save_actuators(self, msg):
        self.actuators.append(msg)

    def latest_rooms(self):
        return ("free-mock-w46", self.rows) if self.rows else (None, [])

    def room_history(self, room_id, minutes):
        return ("free-mock-w46", self.rows[:minutes]) if self.rows else (None, [])


def test_contract_example_messages_are_accepted():
    t = FloorTelemetry.model_validate(telemetry())
    assert t.readings()["co2_ppm"] == 812
    a = FloorActuators.model_validate(actuators())
    assert a.device("vent").operating_state == "on"
    assert a.device("purifier") is None


@pytest.mark.parametrize("changes", [
    {"schema_version": 2},
    {"simulated_at": "2026-11-09T09:02:00"},          # no time zone
    {"step": -1},
    {"room_id": "class/room"},
    {"samples": []},
])
def test_invalid_telemetry_is_rejected(changes):
    with pytest.raises(ValidationError):
        FloorTelemetry.model_validate(telemetry(**changes))


def test_messages_are_routed_by_topic_and_checked_against_the_body():
    store = Store()
    service = FloorService(store=store, client=SimpleNamespace())
    service._on_message(None, None, message("ecotwin/v1/free-mock-w46/telemetry/classroom-1", telemetry()))
    service._on_message(None, None, message("ecotwin/v1/free-mock-w46/actuators/classroom-1", actuators()))
    service._on_message(None, None, message("ecotwin/v1/free-mock-w46/telemetry/office-1", telemetry()))   # mismatch
    service._on_message(None, None, message("ecotwin/v1/free-mock-w46/telemetry/classroom-1", {"bad": 1}))
    service._on_message(None, None, message("ecotwin/v1/free-mock-w46/telemetry/classroom-1", telemetry(), retain=True))
    assert len(store.telemetry) == 1 and len(store.actuators) == 1


def test_snapshot_marks_old_rows_as_stale():
    now = datetime.now(timezone.utc)
    simulated = datetime(2026, 11, 9, 9, 2, tzinfo=timezone(timedelta(hours=3)))
    rows = [
        {"room_id": "classroom-1", "step": 541, "simulated_at": simulated, "received_at": now,
         "temperature_c": 21.4},
        {"room_id": "office-1", "step": 541, "simulated_at": simulated,
         "received_at": now - timedelta(seconds=60), "temperature_c": 22.0},
    ]
    snapshot = FloorService(store=Store(rows), client=SimpleNamespace()).snapshot()
    assert snapshot["run_id"] == "free-mock-w46"
    assert [r["stale"] for r in snapshot["rooms"]] == [False, True]
    assert snapshot["rooms"][0]["simulated_at"] == "2026-11-09T09:02:00+03:00"
    assert "received_at" not in snapshot["rooms"][0]


def test_history_serializes_times():
    simulated = datetime(2026, 11, 9, 9, 2, tzinfo=timezone(timedelta(hours=3)))
    rows = [{"step": 541, "simulated_at": simulated, "co2_ppm": 812.0}]
    history = FloorService(store=Store(rows), client=SimpleNamespace()).history("classroom-1", 60)
    assert history == {"run_id": "free-mock-w46", "room_id": "classroom-1",
                       "readings": [{"step": 541, "simulated_at": "2026-11-09T09:02:00+03:00", "co2_ppm": 812.0}]}


def test_floor_api(monkeypatch):
    class Service:
        def __init__(self, fail=False):
            self.fail = fail

        def start(self):
            pass

        def stop(self):
            pass

        def snapshot(self):
            if self.fail:
                raise RuntimeError("database down")
            return {"run_id": None, "rooms": []}

        def history(self, room_id, minutes):
            return {"run_id": None, "room_id": room_id, "readings": [], "minutes": minutes}

    monkeypatch.setattr("app.main.DemoService", Service)
    monkeypatch.setattr("app.main.FloorService", Service)
    with TestClient(app) as client:
        assert client.get("/api/floor").json() == {"run_id": None, "rooms": []}
        assert client.get("/api/floor/rooms/office-1/history?minutes=30").json()["minutes"] == 30
        assert client.get("/api/floor/rooms/office-1/history?minutes=0").status_code == 422
        app.state.floor_service = Service(fail=True)
        assert client.get("/api/floor").status_code == 503
