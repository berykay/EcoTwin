"""TwinService against messages built by the simulator's own code (contract test, no broker, no DB).

The store is an in-memory fake; the worker thread is not started, the tests
call the handlers directly so every step is deterministic.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "simulator"))

from messaging import messages as sim  # noqa: E402  (simulator package)
from messaging.messages import ActuatorReport, CardRead, MessageIds, RoomFrame, StepFrame  # noqa: E402

from app.twin import messages  # noqa: E402
from app.twin.control import LOW_HOLD as LOW_CO2_HOLD  # noqa: E402
from app.twin.control import ControlInputs, ControlSettings  # noqa: E402
from app.twin.ingest import implausible  # noqa: E402
from app.twin.scenario import ScenarioNotFound, load, reference_rows  # noqa: E402
from app.twin.service import RunConflict, Timeouts, TwinService  # noqa: E402

RUN = "twin-test"
T0 = datetime.fromisoformat("2026-11-09T09:00:00+03:00")


class FakeBus:
    def __init__(self):
        self.published = []
        self.subscriptions = []

    def subscribe(self, topic_filter, handler):
        self.subscriptions.append(topic_filter)

    def publish(self, topic, body):
        self.published.append((topic, body))
        return True

    def acks(self):
        return [b for t, b in self.published if t.endswith("/clock/ack")]

    def commands(self):
        return [b for t, b in self.published if "/commands/" in t]


class FakeStore:
    def __init__(self):
        self.steps = []          # (step, rows, confirmed)
        self.commands = []
        self.runs = {}
        self.statuses = []
        self.paused = set()     

    def set_paused(self, run_id, paused):
        (self.paused.add if paused else self.paused.discard)(run_id)

    def is_paused(self, run_id):
        return run_id in self.paused

    def write_step(self, buffer, confirmed, confirmed_at):
        self.steps.append((buffer.step, {k: list(v) for k, v in buffer.rows.items()}, list(confirmed)))

    def add_commands(self, rows):
        self.commands += rows

    def active_run(self, mode="twin"):
        return next(((r, s) for r, (s, state) in self.runs.items() if state in ("requested", "running")), None)

    def apply_status(self, run_id, request_id, state, reason):
        self.statuses.append((run_id, state, reason))
        if state == "paused":
            self.paused.add(run_id)
        elif state in ("running", "finished", "failed", "rejected"):
            self.paused.discard(run_id)
        if run_id in self.runs:
            self.runs[run_id] = (self.runs[run_id][0], state)
            return state
        return None

    def reference_ids(self):
        rooms, sensors, actuators = reference_rows(load("mock-w46", REPO / "data").config["room_capacity"])
        return {"rooms": {r["id"] for r in rooms}, "sensors": {s["id"] for s in sensors},
                "actuators": {a["id"] for a in actuators}}

    def restore_state(self, run_id):
        return [], {}

    def control_inputs(self, scenario_id):
        from app.twin.control import ControlInputs
        return ControlInputs()

    def alert_changes(self, raised, cleared, at):
        self.alerts = getattr(self, "alerts", []) + [("raise", r["kind"], r["room_id"]) for r in raised] +             [("clear", c) for c in cleared]
        return list(range(len(getattr(self, "alerts", [])), len(getattr(self, "alerts", [])) + len(raised)))

    def ensure_scenario(self, scenario_id, data_dir):
        return load(scenario_id, data_dir)

    # ReportingEvaluation (run_metrics)
    def daily_energy(self, run_id, day_start, day_end):
        return {"classroom-1": 1.5}

    def weekly_compliance(self, run_id, week_start, week_end, limits):
        return {"classroom-1": (600, 0.95, 0.9)}

    def write_metrics(self, rows):
        self.metrics = getattr(self, "metrics", []) + list(rows)

    def create_run(self, run_id, request_id, files, run_type, speed_up):
        self.runs[run_id] = (files.scenario_id, "requested")


class FakeEstimator:
    def __init__(self, state="occupied"):
        self.state = state
        self.calls = []

    def estimate_step(self, run_id, scenario_id, step):
        self.calls.append(step)
        return [{"room_id": "classroom-1", "occupancy_state": self.state}]


def make_service(estimator=None, timeouts=Timeouts()):
    bus, store = FakeBus(), FakeStore()
    service = TwinService(bus, store, REPO / "data", estimator, timeouts, occupancy_async=False)
    service._activate(RUN, "mock-w46", 600)
    return service, bus, store


def room_frame(room="classroom-1", co2=600, vent="standby", last_vent=None, window="closed", ac="standby",
               pm=7.3, temp=21.4):
    samples = ((f"{room}.th", "temperature_c", temp), (f"{room}.th", "relative_humidity_pct", 41.8),
               (f"{room}.aq", "co2_ppm", co2), (f"{room}.aq", "pm25_ugm3", pm))
    reports = (ActuatorReport(f"{room}.ac", ac, 22.0, 0),
               ActuatorReport(f"{room}.vent", vent, None, 5 if vent == "on" else 0, last_vent),
               ActuatorReport(f"{room}.purifier", "standby", None, 0))
    if not room.startswith("classroom"):
        reports = tuple(r for r in reports if not r.actuator_id.endswith(".vent"))
    return RoomFrame(room, samples, reports, window)


def step_messages(step, ids, frames, cards=()):
    """(topic, payload) of one step exactly as the simulator publishes them; the clock is last."""
    out = sim.build_step(RUN, ids, T0, StepFrame(step, tuple(frames), tuple(cards)), 600)
    return [(topic, json.dumps(body).encode()) for topic, body in out]


def feed(service, msgs):
    for topic, payload in msgs:
        service._on_message(topic, payload)


# ---------------------------------------------------------------- parsing and validation

def test_parses_every_simulator_message_kind():
    msgs = step_messages(0, MessageIds(), [room_frame()], [CardRead(12, "student", "p-1")])
    kinds = sorted(messages.parse_floor(t, p).kind for t, p in msgs)
    assert kinds == ["actuators", "card", "clock", "telemetry"] + ["window"] * 12


def test_broken_or_mismatched_messages_are_rejected():
    with pytest.raises(messages.MessageError):
        messages.parse_floor(f"ecotwin/v1/{RUN}/clock", b"not json")
    body = {"schema_version": 1, "run_id": "other", "message_id": "m-1", "step": 0,
            "simulated_at": T0.isoformat(), "speed_up": 600, "data_messages": 1}
    with pytest.raises(messages.MessageError):
        messages.parse_floor(f"ecotwin/v1/{RUN}/clock", json.dumps(body))
    assert messages.floor_topic(f"ecotwin/v1/{RUN}/clock/ack") is None


def test_plausible_range():
    assert implausible("co2_ppm", 812) is None
    assert implausible("co2_ppm", 12000) is not None
    assert implausible("temperature_c", -40) is not None


# ---------------------------------------------------------------- lockstep

def test_complete_step_is_written_then_acknowledged():
    service, bus, store = make_service()
    feed(service, step_messages(0, MessageIds(), [room_frame(), room_frame("office-1")]))
    assert [s for s, _, _ in store.steps] == [0]
    rows = store.steps[0][1]
    assert len(rows["telemetry"]) == 8 and len(rows["actuator_states"]) == 5
    assert len(rows["window_states"]) == 2          # 24 window messages, one row per Room (no change)
    assert bus.acks() == [{"schema_version": 1, "run_id": RUN, "message_id": "a-0000000", "step": 0,
                           "commands_sent": 0}]


def test_clock_first_and_duplicates_do_not_change_the_count():
    service, bus, store = make_service()
    msgs = step_messages(0, MessageIds(), [room_frame()])
    clock, data = msgs[-1], msgs[:-1]
    feed(service, [clock] + data[:5] + data[:5])          # repeats (QoS 1) are not counted
    assert bus.acks() == []
    feed(service, data[5:])
    assert len(bus.acks()) == 1
    feed(service, msgs)                                   # the whole step again: already closed
    assert len(bus.acks()) == 1 and len(store.steps) == 1


def test_messages_of_another_run_are_ignored():
    service, bus, store = make_service()
    service._activate("other-run", "mock-w46")
    feed(service, step_messages(0, MessageIds(), [room_frame()]))
    assert store.steps == [] and bus.acks() == []


def test_incomplete_step_times_out_into_degraded_and_recovers(monkeypatch):
    service, bus, store = make_service(timeouts=Timeouts(data_s=0.5))
    ids = MessageIds()
    msgs = step_messages(0, ids, [room_frame(co2=1500)])
    feed(service, msgs[:-3] + msgs[-1:])                  # two data messages lost
    now = [__import__("time").monotonic() + 1.0]
    monkeypatch.setattr("app.twin.service.time.monotonic", lambda: now[0])
    service._check_timeouts()
    assert service.degraded
    assert bus.acks()[-1]["commands_sent"] == 0 and bus.commands() == []   # no Commands while Degraded
    assert store.steps[0][0] == 0                         # what arrived is still written
    feed(service, step_messages(1, ids, [room_frame(co2=1500)]))
    assert not service.degraded                           # a complete step ends Degraded
    assert bus.acks()[-1]["step"] == 1


# ---------------------------------------------------------------- control and confirmation

def test_high_co2_in_occupied_room_switches_ventilation_on_and_is_confirmed():
    estimator = FakeEstimator("occupied")
    service, bus, store = make_service(estimator)
    ids = MessageIds()
    feed(service, step_messages(0, ids, [room_frame(co2=1100, ac="on")]))
    assert estimator.calls == [0]
    [command] = bus.commands()
    assert command["actuator_id"] == "classroom-1.vent" and command["operating_state"] == "on"
    assert command["step"] == 0 and bus.acks()[-1]["commands_sent"] == 1
    assert store.commands[0]["id"] == command["command_id"] and "CO2" in store.commands[0]["reason"]
    # Simulator applied it: the next IF-02 echoes the id, nothing is sent again.
    feed(service, step_messages(1, ids, [room_frame(co2=1050, vent="on", last_vent=command["command_id"], ac="on")]))
    assert store.steps[-1][2] == [command["command_id"]]
    assert len(bus.commands()) == 1 and bus.acks()[-1]["commands_sent"] == 0


def test_unconfirmed_command_is_sent_again_with_the_same_id():
    service, bus, _ = make_service(FakeEstimator("occupied"))
    ids = MessageIds()
    feed(service, step_messages(0, ids, [room_frame(co2=1100, ac="on")]))
    feed(service, step_messages(1, ids, [room_frame(co2=1150, ac="on")]))   # not applied by the simulator
    first, again = bus.commands()
    assert again["command_id"] == first["command_id"] and again["message_id"] != first["message_id"]
    assert again["step"] == 1 and bus.acks()[-1]["commands_sent"] == 1


def test_no_ventilation_for_an_unoccupied_room():
    service, bus, _ = make_service(FakeEstimator("unoccupied"))
    feed(service, step_messages(0, MessageIds(), [room_frame(co2=1100)]))
    assert bus.commands() == []


def test_ventilation_back_to_standby_after_ten_minutes_below_700():
    service, bus, _ = make_service(FakeEstimator("occupied"))
    ids = MessageIds()
    hold_steps = LOW_CO2_HOLD.seconds // 60
    for k in range(hold_steps + 1):
        feed(service, step_messages(k, ids, [room_frame(co2=650, vent="on", ac="on")]))
    [command] = bus.commands()
    assert command["operating_state"] == "standby" and command["step"] == hold_steps


def test_predictive_control_switches_the_office_ac_on_at_the_professors_card_read():
    for mode, sent in (("predictive", 1), ("rule_based", 0)):
        service, bus, store = make_service()          # no estimator: office-1 at 450 ppm counts as Unoccupied
        store.control_inputs = lambda scenario_id, m=mode: ControlInputs(ControlSettings(m),
                                                                          offices={"p-9": "office-1"})
        service._load_inputs(service.active)
        feed(service, step_messages(0, MessageIds(), [room_frame("office-1", co2=450, temp=17.0)],
                                    [CardRead(12, "professor", "p-9")]))
        assert len(bus.commands()) == sent, mode
        if sent:
            [command] = bus.commands()
            assert command["actuator_id"] == "office-1.ac" and command["operating_state"] == "on"
            assert store.commands[0]["reason_code"] == "card_arrival"


def test_a_stuck_sensor_and_an_actuator_left_on_raise_their_alerts():
    # Occupied, and the readings never change: both Sensors of the Room are stuck after 30 min (UR-PM-08)
    service, _, _ = make_service(FakeEstimator("occupied"))
    ids = MessageIds()
    for k in range(32):
        feed(service, step_messages(k, ids, [room_frame(ac="on")]))
    assert {("stuck", "classroom-1", "classroom-1.aq", None),
            ("stuck", "classroom-1", "classroom-1.th", None)} <= set(service.alerts.active)
    # Unoccupied, and the AC never follows its Standby Command: an anomaly after 20 min (UR-PM-07)
    service, bus, _ = make_service(FakeEstimator("unoccupied"))
    ids = MessageIds()
    for k in range(22):
        feed(service, step_messages(k, ids, [room_frame(ac="on", co2=600 + k % 3, temp=21.4 + 0.1 * (k % 2))]))
    assert any(c["operating_state"] == "standby" for c in bus.commands())
    assert ("anomaly", "classroom-1", None, "classroom-1.ac") in service.alerts.active
    assert not any(k[0] == "stuck" for k in service.alerts.active)


def test_a_sensor_with_an_impossible_reading_is_not_trusted_for_its_other_quantities():
    # A spike sends -40 C with 0 %RH: 0 %RH alone would pass the plausible range (UR-DA-06).
    service, _, store = make_service(FakeEstimator("occupied"))
    feed(service, step_messages(0, MessageIds(), [room_frame(temp=-40.0)]))
    rows = {(r["sensor_id"], r["quantity"]): r for r in store.steps[-1][1]["telemetry"]}
    assert rows[("classroom-1.th", "temperature_c")]["valid"] is False
    rh = rows[("classroom-1.th", "relative_humidity_pct")]
    assert rh["valid"] is False and "another quantity" in rh["rejected_reason"]
    assert rows[("classroom-1.aq", "co2_ppm")]["valid"] is True
    quantities = service.acquisition.rooms["classroom-1"].quantities
    assert "temperature_c" not in quantities and "relative_humidity_pct" not in quantities
    assert quantities["co2_ppm"] == 600


# ---------------------------------------------------------------- runs

def test_start_run_publishes_control_after_activation():
    bus, store = FakeBus(), FakeStore()
    service = TwinService(bus, store, REPO / "data")
    result = service.start_run("mock-w46", "twin", 120)
    [(topic, body)] = bus.published
    assert topic == messages.CONTROL and body["action"] == "start" and body["run_id"] == result["run_id"]
    assert body["scenario_id"] == "mock-w46" and body["speed_up"] == 120
    kind, item = service._queue.get_nowait()
    assert kind == "activate" and item[0] == result["run_id"]
    with pytest.raises(RunConflict):
        service.start_run("mock-w46", "twin", 120)
    with pytest.raises(RunConflict):                      # IF-06: no Baseline Run beside a Twin Run either
        service.start_run("mock-w46", "baseline", 600)
    store.runs.clear()
    with pytest.raises(ScenarioNotFound):
        service.start_run("no-such-scenario", "baseline", 600)


def test_finished_status_ends_the_run():
    service, _, store = make_service()
    store.runs[RUN] = ("mock-w46", "running")
    body = {"schema_version": 1, "run_id": RUN, "message_id": "s-0000002", "request_id": "r-1",
            "state": "finished", "reason": None}
    service._on_message(messages.STATUS, json.dumps(body).encode())
    assert service.active is None and store.statuses[-1] == (RUN, "finished", None)


def test_scenario_files_hold_no_ground_truth():
    files = load("mock-w46", REPO / "data")
    assert files.seed and files.timetable and files.config["office_assignment"]
    rooms, sensors, actuators = reference_rows(files.config["room_capacity"])
    assert len(rooms) == 9 and sum(a["kind"] == "ventilation" for a in actuators) == 2


def test_unknown_rooms_and_devices_are_dropped_not_written():
    service, bus, store = make_service()
    feed(service, step_messages(0, MessageIds(), [room_frame(), room_frame("lab-9")]))
    rows = store.steps[0][1]
    assert {r["sensor_id"].split(".")[0] for r in rows["telemetry"]} == {"classroom-1"}
    assert bus.acks()[-1]["step"] == 0          # the step still closes


def test_occupancy_runner_estimates_the_newest_step_beside_the_lockstep():
    import time as _time
    from app.twin.service import OccupancyRunner
    estimator = FakeEstimator("unoccupied")
    runner = OccupancyRunner(estimator)
    try:
        runner.submit(RUN, "mock-w46", 7)
        deadline = _time.monotonic() + 2
        while runner.latest(RUN)[0] is None and _time.monotonic() < deadline:
            _time.sleep(0.01)
        assert runner.latest(RUN) == (7, {"classroom-1": "unoccupied"})
    finally:
        runner.stop()


# ---------------------------------------------------------------- failures inside a step

def test_database_failure_acknowledges_with_zero_and_degrades():
    service, bus, store = make_service(FakeEstimator("occupied"))

    def broken(*_):
        raise RuntimeError("database down")

    store.write_step = broken
    feed(service, step_messages(0, MessageIds(), [room_frame(co2=1100)]))
    assert service.degraded and bus.commands() == []
    assert bus.acks() == [{"schema_version": 1, "run_id": RUN, "message_id": "a-0000000", "step": 0,
                           "commands_sent": 0}]


def test_commands_that_cannot_be_stored_are_not_sent():
    service, bus, store = make_service(FakeEstimator("occupied"))

    def broken(rows):
        if rows:
            raise RuntimeError("database down")

    store.add_commands = broken
    feed(service, step_messages(0, MessageIds(), [room_frame(co2=1100)]))
    assert bus.commands() == [] and bus.acks()[-1]["commands_sent"] == 0
    assert service.dispatcher.pending == {}


def test_a_dead_estimator_does_not_stop_the_lockstep():
    class Dead:
        skipped = 0

        def submit(self, *_):
            raise RuntimeError("process pool broken")

        def latest(self, _):
            return None, {}

    bus, store = FakeBus(), FakeStore()
    service = TwinService(bus, store, REPO / "data", occupancy_runner=Dead())
    service._activate(RUN, "mock-w46", 600)
    feed(service, step_messages(0, MessageIds(), [room_frame(co2=1100)]))
    assert bus.acks()[-1]["step"] == 0 and service.occupancy is None


def test_command_message_ids_change_with_every_activation():
    service, bus, _ = make_service(FakeEstimator("occupied"))
    feed(service, step_messages(0, MessageIds(), [room_frame(co2=1100, ac="on")]))
    service._activate(RUN, "mock-w46", 600)               # e.g. the backend restarted mid-run
    feed(service, step_messages(1, MessageIds(), [room_frame(co2=1100, ac="on")]))
    first, second = bus.commands()
    assert first["message_id"] != second["message_id"]


def test_liveness():
    service, bus, _ = make_service()
    assert service.liveness("other-run") == {"live": False, "degraded": False, "paused": False}
    feed(service, step_messages(0, MessageIds(), [room_frame()]))
    assert service.liveness(RUN) == {"live": True, "degraded": False, "paused": False}
    service.degraded = True
    assert service.liveness(RUN) == {"live": False, "degraded": True, "paused": False}


def test_a_lost_floor_raises_the_connection_alert_without_a_step(monkeypatch):
    service, bus, store = make_service()
    feed(service, step_messages(0, MessageIds(), [room_frame()]))
    later = __import__("time").monotonic() + 10
    monkeypatch.setattr("app.twin.service.time.monotonic", lambda: later)
    service._check_timeouts()
    assert service.degraded and ("raise", "connection", None) in store.alerts


def test_an_old_occupancy_estimate_is_not_used():
    class Runner:
        skipped = 0

        def submit(self, *_):
            pass

        def latest(self, _):
            return 0, {"classroom-1": "occupied"}

    bus, store = FakeBus(), FakeStore()
    service = TwinService(bus, store, REPO / "data", occupancy_runner=Runner())
    service._activate(RUN, "mock-w46", 600)
    assert service._occupancy(service.active, 5) == {"classroom-1": "occupied"}
    # An estimate a few steps behind the lockstep (Speed-up 600) still counts
    assert service._occupancy(service.active, 30) == {"classroom-1": "occupied"}
    assert service._occupancy(service.active, 31) == {}


# ---------------------------------------------------------------- occupancy inputs and attribution

def test_the_estimator_gets_the_floor_state_of_the_step_from_memory():
    """SDD Table 8: the StepSynchronizer hands the OccupancyEstimator the Room state, the Card
    Read Events and the step, so the estimate needs no database read (UR-OC-01)."""
    class Estimator:
        def __init__(self):
            self.updates = []

        def estimate_update(self, update):
            self.updates.append(update)
            return [{"room_id": "office-1", "occupancy_state": "occupied", "headcount": 1,
                     "co2_headcount": None, "low_confidence": True, "capacity_exceeded": False}]

    estimator = Estimator()
    service, _, store = make_service(estimator)
    store.control_inputs = lambda scenario_id: ControlInputs(ControlSettings("rule_based"), offices={"p-9": "office-1"})
    service._load_inputs(service.active)
    feed(service, step_messages(0, MessageIds(), [room_frame("office-1", co2=800, ac="on", window="open")],
                                [CardRead(12, "professor", "p-9")]))
    feed(service, step_messages(1, MessageIds(), [room_frame("office-1", co2=810, ac="on", window="open")]))
    first, second = estimator.updates
    assert first.step == 0 and not first.contiguous and second.step == 1 and second.contiguous
    [room] = first.rooms
    assert room.room_id == "office-1" and room.quantities["co2_ppm"] == 800 and room.ac_on and room.window_open
    assert first.card_reads[0]["role"] == "professor" and first.card_reads[0]["pseudonym"] == "p-9"
    assert first.card_reads[0]["message_id"]                     # the estimator writes the attribution back
    assert second.card_reads == ()
    assert service.active.estimate.low_confidence == {"office-1"}
    assert service.active.occupancy == {"office-1": "occupied"}


def test_without_an_estimate_an_office_stays_occupied_for_15_min_after_its_co2_drops():
    """UR-OC-03 for the fallback rule: Unoccupied only after 15 min without people."""
    service, bus, _ = make_service()
    ids = MessageIds()
    feed(service, step_messages(0, ids, [room_frame("office-1", co2=900, pm=20.0)]))
    assert bus.commands()[-1]["operating_state"] == "on"                  # purifier: occupied, PM high
    occupied = []
    for k in range(1, 17):
        feed(service, step_messages(k, ids, [room_frame("office-1", co2=600, pm=20.0)]))
        occupied.append(service.control.occupied("office-1", service.acquisition.rooms["office-1"], {},
                                                 service.active.inputs, service.active.last_clock_at))
    assert occupied[:14] == [True] * 14 and occupied[-1] is False


def test_a_silent_window_contact_or_energy_meter_raises_a_sensor_alert():
    """UR-DA-07 covers every Sensor: the window contact and the energy meter too, not only the
    temperature and air-quality Sensors."""
    service, _, _ = make_service(FakeEstimator("occupied"))
    ids = MessageIds()
    feed(service, step_messages(0, ids, [room_frame()]))
    for k in range(1, 5):
        # the window contact and the device report (which carries the energy meter) stop
        msgs = [(t, p) for t, p in step_messages(k, ids, [room_frame()])
                if "/events/window/" not in t and "/actuators/" not in t]
        clock = json.loads(next(p for t, p in msgs if t.endswith("/clock")))
        clock["data_messages"] = len(msgs) - 1
        msgs = [(t, json.dumps(clock).encode() if t.endswith("/clock") else p) for t, p in msgs]
        feed(service, msgs)
    assert ("sensor", "classroom-1", "classroom-1.window", None) in service.alerts.active
    assert ("sensor", "classroom-1", "classroom-1.meter", None) in service.alerts.active
    assert ("sensor", "classroom-1", "classroom-1.th", None) not in service.alerts.active
    assert ("sensor", "classroom-1", "classroom-1.aq", None) not in service.alerts.active
