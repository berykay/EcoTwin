"""Occupant overrides (UR-RC-03..05) through TwinService, fed with the simulator's own messages.

No broker and no database: the store keeps overrides and Commands in memory,
the tests call the step handlers directly (see test_twin.py).
"""

from __future__ import annotations

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from test_twin import REPO, RUN, FakeBus, FakeStore, T0, feed, room_frame, step_messages  # puts simulator/ on the path

from app.auth import User
from app.main import app
from app.twin.control import ControlInputs, ControlSettings
from app.twin.service import OverrideRejected, TwinService
from messaging.messages import ActuatorReport, MessageIds, RoomFrame  # noqa: E402  (simulator package)

OFFICE_1 = User("office-1", "occupant", "office-1")
OFFICE_2 = User("office-2", "occupant", "office-2")


class OverrideStore(FakeStore):
    def __init__(self, override_minutes=60):
        super().__init__()
        self.rows = []
        self.override_minutes = override_minutes

    def control_inputs(self, scenario_id):
        return ControlInputs(ControlSettings(override_minutes=self.override_minutes))

    def add_override(self, run_id, actuator_id, user, state, setpoint_c, starts_at, ends_at):
        self.rows.append({"id": len(self.rows) + 1, "run_id": run_id, "actuator_id": actuator_id,
                          "user_id": user["id"], "state": state, "setpoint_c": setpoint_c,
                          "starts_at": starts_at, "ends_at": ends_at, "ended_by": None})
        return len(self.rows)

    def override(self, override_id):
        return next((dict(r) for r in self.rows if r["id"] == override_id), None)

    def end_override(self, override_id, at, user):
        """Like TwinStore: the row stays; ends_at is pulled back and the canceller recorded."""
        row = next(r for r in self.rows if r["id"] == override_id)
        if row["ended_by"] is None and at < row["ends_at"]:
            row["ends_at"], row["ended_by"] = max(at, row["starts_at"]), user["id"]

    def open_overrides(self, run_id):
        return []

    def overrides(self, run_id, limit=50):
        confirmed = {c for _, _, done in self.steps for c in done}
        out = []
        for r in reversed(self.rows):
            command = next((c for c in self.commands if c["source"] == "override"
                            and c["actuator_id"] == r["actuator_id"]
                            and r["starts_at"] <= c["published_at"] < r["ends_at"]), None)
            out.append({**r, "command_id": command["id"] if command else None,
                        "confirmed_at": T0 if command and command["id"] in confirmed else None})
        return out


def make(override_minutes=60):
    bus, store = FakeBus(), OverrideStore(override_minutes)
    service = TwinService(bus, store, REPO / "data", None, occupancy_async=False)
    service._activate(RUN, "mock-w46", 600)
    return service, bus, store


def office(step, ids, service, ac="standby", setpoint_command=None, **kw):
    """One step of office-1; the AC reports the given state (and confirms its last Command)."""
    last = setpoint_command
    frame = room_frame("office-1", ac=ac, **kw)
    if last is not None:
        reports = tuple(ActuatorReport(r.actuator_id, r.operating_state, r.setpoint_c, r.energy_wh,
                                       last if r.actuator_id == "office-1.ac" else r.last_command_id)
                        for r in frame.reports)
        frame = RoomFrame(frame.room_id, frame.samples, reports, frame.window_at_start)
    feed(service, step_messages(step, ids, [frame]))


def override_commands(bus):
    return [c for c in bus.commands() if c["source"] == "override"]


def test_an_override_needs_a_running_step():
    service, _, _ = make()
    with pytest.raises(OverrideRejected) as exc:
        service.create_override(OFFICE_1, "office-1.ac", "on", 23.0)
    assert exc.value.status == 409


def test_override_is_sent_from_the_next_step_and_confirmed():
    service, bus, store = make()
    ids = MessageIds()
    office(0, ids, service)
    answer = service.create_override(OFFICE_1, "office-1.ac", "on", 23.0)
    assert answer["state"] == "pending" and answer["command_id"] is None
    assert answer["starts_at"] == T0 + timedelta(minutes=1)
    assert answer["ends_at"] - answer["starts_at"] == timedelta(minutes=1 + 60)

    office(1, ids, service)
    [command] = override_commands(bus)
    assert (command["actuator_id"], command["operating_state"], command["setpoint_c"]) == ("office-1.ac", "on", 23.0)
    assert store.commands[-1]["reason_code"] == "override"
    assert service.list_overrides()["items"][0]["state"] == "pending"

    office(2, ids, service, ac="on", setpoint_command=command["command_id"])
    [item] = service.list_overrides(room_id="office-1")["items"]
    assert (item["state"], item["command_id"]) == ("active", command["command_id"])
    assert service.list_overrides(room_id="office-2")["items"] == []


def test_override_rules():
    service, _, _ = make()
    office(0, MessageIds(), service)
    for user, actuator, state, setpoint, status in [
        (OFFICE_2, "office-1.ac", "on", None, 403),        # not the Occupant's Room
        (OFFICE_1, "office-1.vent", "on", None, 404),      # offices have no ventilation unit
        (OFFICE_1, "office-1.purifier", "on", 21.0, 422),  # only an AC has a Setpoint
    ]:
        with pytest.raises(OverrideRejected) as exc:
            service.create_override(user, actuator, state, setpoint)
        assert exc.value.status == status
    service.create_override(OFFICE_1, "office-1.ac", None, 30.0)
    assert service.overrides["office-1.ac"].setpoint_c == 26.0           # Setpoint Range (UR-CT-08)
    with pytest.raises(OverrideRejected) as exc:
        service.create_override(OFFICE_1, "office-1.ac", "on", 22.0)     # one active override per device
    assert exc.value.status == 409


def test_the_ten_minute_rule_holds_an_override():
    service, bus, _ = make()
    ids = MessageIds()
    office(0, ids, service, ac="standby")
    office(1, ids, service, ac="on")             # the AC changed in step 1: no change before 10 min
    answer = service.create_override(OFFICE_1, "office-1.ac", "standby", None)
    assert answer["state"] == "held"
    assert answer["held_until"] == T0 + timedelta(minutes=1) + timedelta(minutes=10)
    office(2, ids, service, ac="on")
    assert override_commands(bus) == []
    assert service.list_overrides()["items"][0]["state"] == "held"
    for step in range(3, 12):
        office(step, ids, service, ac="on")
    assert [c["operating_state"] for c in override_commands(bus)][:1] == ["standby"]


def test_a_one_minute_override_is_sent_before_it_runs_out():
    service, bus, _ = make(override_minutes=1)
    ids = MessageIds()
    office(0, ids, service)
    answer = service.create_override(OFFICE_1, "office-1.ac", "on", 23.0)
    assert answer["ends_at"] == answer["starts_at"] + timedelta(minutes=2)    
    office(1, ids, service)                                                  
    [command] = override_commands(bus)
    assert (command["actuator_id"], command["operating_state"]) == ("office-1.ac", "on")
    assert service.list_overrides()["items"][0]["state"] == "pending"        
    for step in range(2, 4):
        office(step, ids, service)
    assert service.overrides == {}                                           


def test_a_short_override_is_not_used_up_by_the_ten_minute_hold():
    service, bus, store = make(override_minutes=5)
    ids = MessageIds()
    office(0, ids, service, ac="standby")
    office(1, ids, service, ac="on")                                         
    answer = service.create_override(OFFICE_1, "office-1.ac", "standby", None)
    assert answer["state"] == "held"
    assert answer["ends_at"] == answer["held_until"] + timedelta(minutes=5)  
    for step in range(2, 16):
        office(step, ids, service, ac="on")
    [first, *_] = [c for c in store.commands if c["source"] == "override"]
    assert first["state"] == "standby"                                       
    assert answer["held_until"] <= first["published_at"] < answer["ends_at"]


def test_cancel_and_expiry_return_control_to_the_twin():
    service, bus, store = make(override_minutes=3)
    ids = MessageIds()
    office(0, ids, service)
    first = service.create_override(OFFICE_1, "office-1.purifier", "on", None)
    with pytest.raises(OverrideRejected) as exc:
        service.end_override(OFFICE_2, first["override_id"])
    assert exc.value.status == 403
    service.end_override(OFFICE_1, first["override_id"])           # cancelled the moment it was made
    assert service.overrides == {}
    [item] = service.list_overrides()["items"]
    assert item["state"] == "ended"
    assert (item["ended_by"], item["ended_at"]) == ("office-1", item["starts_at"])   # who and when
    assert [r["ended_by"] for r in store.rows] == ["office-1"]     # the record stays

    second = service.create_override(OFFICE_1, "office-1.purifier", "on", None)
    for step in range(1, 5):
        office(step, ids, service)
    assert "office-1.purifier" not in service.overrides       # 3 min later it ended by itself
    items = {i["override_id"]: i for i in service.list_overrides()["items"]}
    assert items[second["override_id"]]["state"] == "ended"
    assert (items[second["override_id"]]["ended_by"], items[second["override_id"]]["ended_at"]) == (None, None)
    assert items[first["override_id"]]["ended_by"] == "office-1"             # both are still listed


# ---------------------------------------------------------------- the API

client = TestClient(app)


def bearer(username, password):
    return {"Authorization": "Bearer " + client.post("/api/session", json={"username": username,
                                                                             "password": password}).json()["token"]}


def test_override_api(monkeypatch):
    service, _, _ = make()
    office(0, MessageIds(), service)
    monkeypatch.setattr(app.state, "twin", service, raising=False)
    body = {"actuator_id": "office-1.ac", "operating_state": "on", "setpoint_c": 23.5}

    assert client.post("/api/overrides", json=body).status_code == 401
    assert client.post("/api/overrides", json=body, headers=bearer("operator", "123")).status_code == 403
    assert client.post("/api/overrides", json=body, headers=bearer("office-2", "oda 2")).status_code == 403
    assert client.post("/api/overrides", json={"actuator_id": "office-1.ac"},
                       headers=bearer("office-1", "oda 1")).status_code == 422

    created = client.post("/api/overrides", json=body, headers=bearer("office-1", "oda 1"))
    assert created.status_code == 201
    answer = created.json()
    assert answer["state"] == "pending" and answer["starts_at"] == "2026-11-09T09:01:00+03:00"
    assert client.post("/api/overrides", json=body, headers=bearer("office-1", "oda 1")).status_code == 409

    listed = client.get("/api/overrides", params={"room_id": "office-1"}).json()
    assert [i["override_id"] for i in listed["items"]] == [answer["override_id"]]
    assert client.delete(f"/api/overrides/{answer['override_id']}",
                         headers=bearer("office-1", "oda 1")).status_code == 204
    assert client.delete("/api/overrides/999", headers=bearer("office-1", "oda 1")).status_code == 404
    [ended] = client.get("/api/overrides", params={"room_id": "office-1"}).json()["items"]   # still listed
    assert (ended["state"], ended["ended_by"]) == ("ended", "office-1")
    assert ended["ended_at"] == ended["starts_at"] == "2026-11-09T09:01:00+03:00"


# ---------------------------------------------------------------- the store, against the compose PostgreSQL

def test_store_keeps_overrides_with_their_commands():
    from datetime import datetime

    from sqlalchemy import text

    from app.auth import user_row
    from app.db import SessionLocal
    from app.twin.store import TwinStore
    try:
        with SessionLocal() as s:
            s.execute(text("SELECT 1 FROM overrides LIMIT 1"))
    except Exception as exc:  # no database, or not migrated
        pytest.skip(f"no migrated PostgreSQL: {exc}")
    store = TwinStore(SessionLocal)
    files = store.ensure_scenario("mock-w46", REPO / "data")
    run_id = f"test-overrides-{datetime.now().strftime('%H%M%S%f')}"
    store.create_run(run_id, f"r-{run_id}", files, "twin", 600)
    start = T0 + timedelta(minutes=1)
    try:
        first = store.add_override(run_id, "office-1.ac", user_row(OFFICE_1), "on", 23.0, start,
                                   start + timedelta(minutes=60))
        second = store.add_override(run_id, "office-1.purifier", user_row(OFFICE_1), "on", None, start,
                                    start + timedelta(minutes=60))
        store.add_commands([{"id": f"cmd-{run_id}", "run_id": run_id, "message_id": "c-1", "step": 1,
                             "actuator_id": "office-1.ac", "state": "on", "setpoint_c": 23.0, "source": "override",
                             "reason": "Occupant override", "reason_code": "override",
                             "published_at": start + timedelta(minutes=1)}])
        rows = {r["id"]: r for r in store.overrides(run_id)}
        assert rows[first]["command_id"] == f"cmd-{run_id}" and rows[first]["confirmed_at"] is None
        assert rows[second]["command_id"] is None
        assert store.override(first)["user_id"] == "office-1"

        third = store.add_override(run_id, "office-1.ac", user_row(OFFICE_1), "standby", None, start,
                                   start + timedelta(minutes=60))

        store.end_override(second, start + timedelta(minutes=5), user_row(OFFICE_1))
        ended = store.override(second)
        assert (ended["ends_at"], ended["ended_by"]) == (start + timedelta(minutes=5), "office-1")
        store.end_override(first, start, user_row(OFFICE_1))      # cancelled the moment it began: kept
        kept = store.override(first)
        assert kept is not None and kept["ends_at"] == kept["starts_at"] == start and kept["ended_by"] == "office-1"
        store.end_override(first, start + timedelta(minutes=9), user_row(OFFICE_2))   # an ended one stays as it was
        assert store.override(first)["ended_by"] == "office-1"
        assert store.override(third)["ended_by"] is None
        assert {r["id"]: r["ended_by"] for r in store.overrides(run_id)} == {
            first: "office-1", second: "office-1", third: None}              
        assert [o["id"] for o in store.open_overrides(run_id)] == [third]    
    finally:
        with SessionLocal() as s:
            s.execute(text("DELETE FROM runs WHERE id = :r"), {"r": run_id})
            s.commit()
