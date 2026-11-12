"""Sign-in and roles (UR-CN-05): POST /api/session, signed tokens, role checks on writes."""

from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from app import auth
from app.main import app

# The lifespan is not started: no broker, no database.
client = TestClient(app)


def token(username: str, password: str) -> str:
    response = client.post("/api/session", json={"username": username, "password": password})
    assert response.status_code == 200, response.text
    return response.json()["token"]


def bearer(value: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {value}"}


@pytest.mark.parametrize("username,password,role,room", [
    ("operator", "123", "operator", None),
    ("office-3", "Oda 3", "occupant", "office-3"),
    ("office-3", "oda3", "occupant", "office-3"),
    ("head-office", "BAŞKAN", "occupant", "head-office"),
    ("classroom-2", "derslik 2", "occupant", "classroom-2"),
    ("viewer", "", "viewer", None),
])
def test_demo_accounts_sign_in(username, password, role, room):
    response = client.post("/api/session", json={"username": username, "password": password})
    assert response.status_code == 200
    body = response.json()
    assert (body["role"], body["room_id"]) == (role, room)
    assert body["token"] and body["expires_at"]
    assert auth.read_token(body["token"]) == auth.User(username, role, room)


@pytest.mark.parametrize("username,password", [("operator", "1234"), ("office-3", "oda 4"), ("nobody", "123")])
def test_wrong_password_or_user_is_401(username, password):
    assert client.post("/api/session", json={"username": username, "password": password}).status_code == 401


def test_tokens_are_signed_and_expire():
    user = auth.User("operator", "operator", None)
    value, _ = auth.issue_token(user, now=time.time())
    body, signature = value.split(".")
    assert auth.read_token(value) == user
    assert auth.read_token(f"{body}.{signature[:-2]}xx") is None           # tampered signature
    forged = auth._b64(b'{"sub":"office-1","role":"operator","room":null,"exp":9999999999}')
    assert auth.read_token(f"{forged}.{signature}") is None                # other claims, old signature
    old, _ = auth.issue_token(user, now=time.time() - auth.SESSION_HOURS * 3600 - 10)
    assert auth.read_token(old) is None


def test_passwords_are_stored_as_salted_hashes():
    first, second = auth.hash_password("123"), auth.hash_password("123")
    assert first != second and "123" not in first
    assert auth.check_password("123", first) and not auth.check_password("124", first)


class FakeTwin:
    def __init__(self):
        self.started = []

    def start_run(self, scenario_id, run_type, speed_up):
        self.started.append((scenario_id, run_type, speed_up))
        return {"run_id": "twin-x", "request_id": "r-1", "state": "requested"}


def test_run_control_needs_the_operator(monkeypatch):
    twin = FakeTwin()
    monkeypatch.setattr(app.state, "twin", twin, raising=False)
    body = {"scenario_id": "mock-w46", "run_type": "twin", "speed_up": 600}

    assert client.post("/api/runs", json=body).status_code == 401
    assert client.post("/api/runs", json=body, headers=bearer("not-a-token")).status_code == 401
    assert client.post("/api/runs", json=body, headers=bearer(token("office-1", "oda 1"))).status_code == 403
    assert client.post("/api/runs", json=body, headers=bearer(token("viewer", ""))).status_code == 403
    assert twin.started == []

    response = client.post("/api/runs", json=body, headers=bearer(token("operator", "123")))
    assert response.status_code == 202
    assert twin.started == [("mock-w46", "twin", 600)]


def test_reading_needs_no_session():
    # The Viewer reads without signing in; without a twin the run list is simply unavailable.
    assert client.get("/api/runs").status_code in (200, 503)
