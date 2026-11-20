import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.main import app
from app.schemas.demo import decode_telemetry
from app.services.demo import BrokerUnavailable, DemoService, COMMAND_TOPIC


def payload(**changes):
    data = {
        "schema_version": 1,
        "scenario_id": "demo-v1",
        "run_id": "run-a",
        "room_id": "demo-room",
        "sequence": 0,
        "simulated_at": "2030-01-01T09:00:00Z",
        "temperature_c": 22.0,
        "co2_ppm": 1100.0,
        "ventilation_on": False,
        "last_command_id": None,
    }
    data.update(changes)
    return data


@pytest.mark.parametrize(
    "changes",
    [
        {"ventilation_on": "false"},
        {"schema_version": True},
        {"simulated_at": "2030-01-01T09:00:00"},
        {"temperature_c": 60.1},
        {"temperature_c": float("inf")},
        {"co2_ppm": 349.0},
        {"sequence": -1},
        {"room_id": "another-room"},
    ],
)
def test_telemetry_rejects_invalid_contract_values(changes):
    with pytest.raises(ValidationError):
        decode_telemetry(json.dumps(payload(**changes)).encode())


class FakePublishInfo:
    rc = 0

    def __init__(self, acknowledged=True):
        self.acknowledged = acknowledged

    def wait_for_publish(self, timeout):
        assert timeout > 0

    def is_published(self):
        return self.acknowledged


class FakeMqttClient:
    def __init__(self, acknowledged=True):
        self.acknowledged = acknowledged
        self.calls = []

    def publish(self, topic, payload, qos, retain):
        self.calls.append((topic, json.loads(payload), qos, retain))
        return FakePublishInfo(self.acknowledged)


def test_subscriber_validates_and_persists_wire_json_without_callback_crash():
    class Store:
        def __init__(self):
            self.rows = []

        def insert(self, telemetry):
            self.rows.append(telemetry)

    store = Store()
    service = DemoService(store=store, client=FakeMqttClient())
    valid = SimpleNamespace(payload=json.dumps(payload()).encode(), retain=False)
    invalid = SimpleNamespace(payload=b'{"ventilation_on":"false"}', retain=False)
    retained = SimpleNamespace(payload=json.dumps(payload(sequence=1)).encode(), retain=True)

    service._on_message(None, None, valid)
    service._on_message(None, None, invalid)
    service._on_message(None, None, retained)

    assert len(store.rows) == 1
    assert store.rows[0].simulated_at.utcoffset() == timedelta(0)


def test_publish_requires_connection_and_qos_acknowledgement():
    client = FakeMqttClient()
    service = DemoService(client=client)
    with pytest.raises(BrokerUnavailable):
        service.publish_ventilation(True)

    service.connected.set()
    command_id = service.publish_ventilation(True)
    topic, body, qos, retain = client.calls[0]
    assert topic == COMMAND_TOPIC
    assert body == {
        "schema_version": 1,
        "room_id": "demo-room",
        "command_id": command_id,
        "enabled": True,
    }
    assert qos == 1 and retain is False

    service.client = FakeMqttClient(acknowledged=False)
    with pytest.raises(BrokerUnavailable):
        service.publish_ventilation(False)


def sign_in(client, username, password):
    token = client.post("/api/session", json={"username": username, "password": password}).json()["token"]
    return {"Authorization": f"Bearer {token}"}


def test_ventilation_api_is_strict_and_maps_broker_failure(monkeypatch):
    class Service:
        def start(self):
            pass

        def stop(self):
            pass

        def publish_ventilation(self, enabled):
            raise BrokerUnavailable()

    monkeypatch.setattr("app.main.DemoService", Service)
    with TestClient(app) as client:
        operator = sign_in(client, "operator", "123")
        invalid = client.post("/api/demo/ventilation", json={"enabled": "true"}, headers=operator)
        unavailable = client.post("/api/demo/ventilation", json={"enabled": True}, headers=operator)
    assert invalid.status_code == 422
    assert unavailable.status_code == 503


def test_ventilation_api_needs_an_operator_session(monkeypatch):
    published = []

    class Service:
        def start(self):
            pass

        def stop(self):
            pass

        def publish_ventilation(self, enabled):
            published.append(enabled)
            return "command-1"

    monkeypatch.setattr("app.main.DemoService", Service)
    url, body = "/api/demo/ventilation", {"enabled": True}
    with TestClient(app) as client:
        assert client.post(url, json=body).status_code == 401                          # no token
        assert client.post(url, json=body, headers={"Authorization": "Bearer nope"}).status_code == 401
        occupant = sign_in(client, "office-1", "oda 1")
        assert client.post(url, json=body, headers=occupant).status_code == 403        # wrong role
        assert published == []                                                          # nothing was published

        operator = client.post(url, json=body, headers=sign_in(client, "operator", "123"))
    assert operator.status_code == 202 and operator.json()["enabled"] is True
    assert published == [True]
