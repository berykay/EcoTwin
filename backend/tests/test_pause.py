"""Pause, resume and fast-forward of a twin run (IF-06): the twin's side and the API."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient
from test_twin import RUN, feed, make_service, room_frame, step_messages  # puts simulator/ on the path

from app.main import app
from app.twin import messages
from app.twin.service import RunConflict
from messaging import messages as sim  # noqa: E402  (simulator package)
from messaging.messages import MessageIds  # noqa: E402


def controls(bus):
    return [b for t, b in bus.published if t == messages.CONTROL]


def status(state, reason=None, request_id="r-x"):
    return json.dumps(sim.status(RUN, "s-1", request_id, state, reason)).encode()


def test_the_simulator_and_the_twin_agree_on_the_control_messages():
    assert sim.parse_control(json.dumps(messages.control_pause("r-1", RUN))).action == "pause"
    assert sim.parse_control(json.dumps(messages.control_resume("r-2", RUN))).action == "resume"
    request = sim.parse_control(json.dumps(messages.control_fast_forward("r-3", RUN, 1440)))
    assert (request.action, request.until_step) == ("fast_forward", 1440)
    assert messages.parse_status(status("paused")).state == "paused"


def test_a_paused_run_is_not_degraded(monkeypatch):
    service, bus, _ = make_service()
    feed(service, step_messages(0, MessageIds(), [room_frame()]))
    service.pause_run(RUN)
    assert controls(bus)[-1]["action"] == "pause" and service.paused
    service._on_message(messages.STATUS, status("paused"))
    now = [__import__("time").monotonic() + 60]           # a minute without a clock
    monkeypatch.setattr("app.twin.service.time.monotonic", lambda: now[0])
    service._check_timeouts()
    assert not service.degraded
    assert service.liveness(RUN) == {"live": True, "degraded": False, "paused": True}

    service._on_message(messages.STATUS, status("running", "resumed"))
    assert not service.paused
    service._check_timeouts()                             # the clock time-out counts from the resume
    assert not service.degraded
    now[0] += 10
    service._check_timeouts()
    assert service.degraded                               # but a run that does not come back is lost
    
def test_a_paused_run_is_still_paused_after_a_restart():
    service, bus, store = make_service()
    feed(service, step_messages(0, MessageIds(), [room_frame()]))
    service.pause_run(RUN)
    assert RUN in store.paused                            # the flag is saved, not only held in memory

    restarted = type(service)(bus, store, service.data_dir, None, service.timeouts, occupancy_async=False)
    restarted._activate(RUN, "mock-w46", 600)             # what start() does with the run the store still has
    assert restarted.paused
    assert restarted.liveness(RUN) == {"live": True, "degraded": False, "paused": True}
    restarted.resume_run(RUN)
    assert not restarted.paused and RUN not in store.paused

    service.store.paused.add(RUN)
    service._on_message(messages.STATUS, status("finished"))   # a finished run is not held any more
    assert RUN not in store.paused

def test_fast_forward_skips_to_a_later_step():
    service, bus, _ = make_service()
    ids = MessageIds()
    feed(service, step_messages(0, ids, [room_frame()]))
    answer = service.fast_forward(RUN, 3)
    assert answer["until_step"] == 4 and controls(bus)[-1]["until_step"] == 4
    assert service.status()["fast_forward_until_step"] == 4
    feed(service, step_messages(4, ids, [room_frame()]))   # steps 1-3 were skipped: the next one is 4
    assert service.status()["fast_forward_until_step"] is None
    assert [a["step"] for a in bus.acks()] == [0, 4]
    assert not service.degraded

def test_a_paused_run_cannot_be_fast_forwarded():
    service, bus, _ = make_service()
    feed(service, step_messages(0, MessageIds(), [room_frame()]))
    service.pause_run(RUN)
    sent = len(controls(bus))
    with pytest.raises(RunConflict):
        service.fast_forward(RUN, 60)
    assert len(controls(bus)) == sent                      
    assert service.status()["fast_forward_until_step"] is None
    service.resume_run(RUN)
    assert service.fast_forward(RUN, 60)["until_step"] == 61   

def test_only_the_followed_twin_run_is_paused():
    service, _, _ = make_service()
    with pytest.raises(RunConflict):
        service.pause_run("other-run")


class Store:
    def __init__(self, runs):
        self.runs = runs

    def run(self, run_id):
        return self.runs.get(run_id)


def test_pause_api(monkeypatch):
    service, bus, _ = make_service()
    feed(service, step_messages(0, MessageIds(), [room_frame()]))
    service.store = Store({RUN: {"run_type": "twin", "state": "running"},
                           "base-1": {"run_type": "baseline", "state": "running"}})
    monkeypatch.setattr(app.state, "twin", service, raising=False)
    client = TestClient(app)
    token = client.post("/api/session", json={"username": "operator", "password": "123"}).json()["token"]
    auth = {"Authorization": f"Bearer {token}"}

    assert client.post(f"/api/runs/{RUN}/pause").status_code == 401
    assert client.post(f"/api/runs/{RUN}/pause", headers=auth).status_code == 202
    paused_forward = client.post(f"/api/runs/{RUN}/fast-forward", json={"minutes": 60}, headers=auth)
    assert paused_forward.status_code == 409               
    assert client.post(f"/api/runs/{RUN}/resume", headers=auth).status_code == 202
    forward = client.post(f"/api/runs/{RUN}/fast-forward", json={"minutes": 60}, headers=auth)
    assert forward.status_code == 202 and forward.json()["until_step"] == 61
    assert client.post(f"/api/runs/{RUN}/fast-forward", json={"minutes": 0}, headers=auth).status_code == 422
    assert client.post("/api/runs/base-1/pause", headers=auth).status_code == 409
    assert client.post("/api/runs/nobody/pause", headers=auth).status_code == 404
    assert [c["action"] for c in controls(bus)] == ["pause", "resume", "fast_forward"]
