"""GET/PUT /api/settings (UR-CT-09, UR-CT-10, UR-RC-03).

Validation and roles need no database. The round trip runs against the compose
PostgreSQL (localhost:5433) and is skipped without one; it puts the settings
back as they were and removes its audit rows.
"""

from __future__ import annotations

import copy

import pytest
from fastapi.testclient import TestClient

from app import auth
from app.main import app

client = TestClient(app)


def bearer(username: str, password: str) -> dict[str, str]:
    response = client.post("/api/session", json={"username": username, "password": password})
    return {"Authorization": f"Bearer {response.json()['token']}"}


BODY = {"control_mode": "rule_based", "override_minutes": 60,
        "rooms": [{"room_id": "office-1", "comfort_min_c": 20, "comfort_max_c": 24,
                   "co2_limit_ppm": 1000, "pm25_limit_ugm3": 15}]}


def test_only_the_operator_changes_settings():
    assert client.put("/api/settings", json=BODY).status_code == 401
    assert client.put("/api/settings", json=BODY, headers=bearer("office-1", "oda 1")).status_code == 403
    assert client.put("/api/settings", json=BODY, headers=bearer("viewer", "")).status_code == 403


@pytest.mark.parametrize("change", [
    {"control_mode": "eco"},
    {"override_minutes": 0},
    {"rooms": [{**BODY["rooms"][0], "comfort_min_c": 24, "comfort_max_c": 22}]},     # band upside down
    {"rooms": [{**BODY["rooms"][0], "comfort_min_c": 16}]},                          # below the Setpoint Range
    {"rooms": [{**BODY["rooms"][0], "co2_limit_ppm": 0}]},
    {"rooms": [BODY["rooms"][0], BODY["rooms"][0]]},                                  # a room twice
])
def test_invalid_settings_are_422(change):
    response = client.put("/api/settings", json={**BODY, **change}, headers=bearer("operator", "123"))
    assert response.status_code == 422


@pytest.fixture(scope="module")
def store():
    from sqlalchemy import text

    from app.db import SessionLocal
    from app.twin.store import TwinStore
    try:
        with SessionLocal() as s:
            s.execute(text("SELECT 1 FROM settings_changes LIMIT 1"))
    except Exception as exc:  # no database, or not migrated
        pytest.skip(f"no migrated PostgreSQL: {exc}")
    return TwinStore(SessionLocal)


def test_settings_round_trip_with_audit(store, monkeypatch):
    from sqlalchemy import text

    original = store.settings()
    if not original["rooms"]:
        pytest.skip("the database has no Rooms yet (no scenario loaded)")
    monkeypatch.setattr(app.state, "twin", None, raising=False)
    monkeypatch.setattr(app.state, "store", store, raising=False)
    with store._session() as s:
        last_audit = s.execute(text("SELECT coalesce(max(id), 0) FROM settings_changes")).scalar()

    wanted = copy.deepcopy(original)
    wanted["control_mode"] = "manual" if original["control_mode"] != "manual" else "predictive"
    wanted["override_minutes"] = 45
    wanted["rooms"][0].update(comfort_min_c=21.0, comfort_max_c=25.0, co2_limit_ppm=950.0)
    try:
        saved = client.put("/api/settings", json=wanted, headers=bearer("operator", "123"))
        assert saved.status_code == 200
        assert saved.json() == wanted
        assert client.get("/api/settings").json() == wanted
        with store._session() as s:
            audit = s.execute(text("SELECT user_id, before, after FROM settings_changes WHERE id > :i ORDER BY id"),
                              {"i": last_audit}).all()
        assert [(a.user_id, a.before, a.after) for a in audit] == [("operator", original, wanted)]

        unknown = copy.deepcopy(wanted)
        unknown["rooms"].append({**wanted["rooms"][0], "room_id": "office-99"})
        assert client.put("/api/settings", json=unknown, headers=bearer("operator", "123")).status_code == 422
    finally:
        store.save_settings(original, auth.user_row(auth.User("operator", "operator", None)))
        with store._session() as s:
            s.execute(text("DELETE FROM settings_changes WHERE id > :i"), {"i": last_audit})
            s.commit()
    assert store.settings() == original
