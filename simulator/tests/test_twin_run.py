"""End-to-end tests of the full-floor simulator with an in-memory bus and a fake EcoTwin."""

import csv
import json
import shutil
import tempfile
import threading
import time
import unittest
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

from messaging import messages, topics
from messaging.bus import InMemoryBus
from messaging.lockstep import Timeouts
from runner import Pacing, Server, StepEvents, baseline_run, twin_run
from scenarios.loader import DEFAULT_DATA_DIR, OccupancyEvent, load_scenario
from tools.fake_twin import CommandSpec, FakeTwin

FAST = Timeouts(ack_s=0.3, commands_s=0.15)
RUN = "twin-test"
MOCK = load_scenario("mock-w46")


def scenario(*events):
    """The mock Scenario with only the given occupancy events."""
    return replace(MOCK, occupancy=sorted(events, key=lambda e: e.time))


def event(minutes, seconds, kind, room_id=None, role=None, pseudonym=None, count=None):
    return OccupancyEvent(MOCK.start + timedelta(minutes=minutes, seconds=seconds), room_id, kind,
                          role, pseudonym, count)


def bodies(bus, topic):
    return [json.loads(payload) for t, payload in bus.published if t == topic]


def read_log(path):
    with open(path, encoding="utf-8") as file:
        return list(csv.DictReader(line for line in file if not line.startswith("#")))


class TwinRunTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.bus = InMemoryBus()

    def run_twin(self, sc, steps, policy=None, drop_acks=(), stop=None, speed_up=600, pacing=None):
        twin = FakeTwin(self.bus, RUN, policy, drop_acks)
        path = self.tmp / "log.csv"
        outcome = twin_run(sc, RUN, self.bus, speed_up, path, FAST, stop, steps, pacing)
        return twin, outcome, path

    def in_thread(self, **kwargs):
        result = {}
        thread = threading.Thread(target=lambda: result.update(zip(("twin", "outcome", "path"),
                                                                   self.run_twin(scenario(), **kwargs))))
        thread.start()
        self.addCleanup(thread.join, 10)
        return thread, result

    def test_every_step_is_complete_and_counted(self):
        twin, outcome, path = self.run_twin(scenario(), 3)
        self.assertEqual(outcome, "finished")
        self.assertEqual([c["data_messages"] for c in twin.clocks], [126, 126, 126])
        self.assertEqual([twin.data_messages[k] for k in range(3)], [126, 126, 126])
        self.assertEqual(len(read_log(path)), 3 * 9)
        telemetry = bodies(self.bus, topics.telemetry(RUN, "classroom-1"))[0]
        self.assertEqual([s["quantity"] for s in telemetry["samples"]],
                         ["temperature_c", "relative_humidity_pct", "co2_ppm", "pm25_ugm3"])
        self.assertIsInstance(telemetry["samples"][2]["value"], int)

    def test_command_takes_effect_from_the_next_step(self):
        policy = lambda step, clock: [CommandSpec("office-1.ac", "on", 24.0)] if step == 1 else []
        _, _, path = self.run_twin(scenario(), 4, policy)
        reports = {b["step"]: b["actuators"][0] for b in bodies(self.bus, topics.actuators(RUN, "office-1"))}
        self.assertEqual((reports[1]["operating_state"], reports[1]["last_command_id"]), ("standby", None))
        self.assertEqual((reports[2]["operating_state"], reports[2]["setpoint_c"], reports[2]["last_command_id"]),
                         ("on", 24.0, "cmd-00001-0"))
        self.assertGreater(reports[2]["energy_wh"], 0)
        rows = {(r["step"], r["room_id"]): r for r in read_log(path)}
        self.assertEqual(rows[("1", "office-1")]["ac_state"], "standby")
        self.assertEqual((rows[("2", "office-1")]["ac_state"], rows[("2", "office-1")]["ac_setpoint_c"]), ("on", "24.0"))

    def test_window_changes_and_card_reads_are_published_at_their_second(self):
        sc = scenario(event(1, 17, "window_open", "office-2"),
                      event(1, 47, "card_read", role="professor", pseudonym="p-3fb1c9"),
                      event(2, 0, "window_close", "office-2"))
        twin, _, path = self.run_twin(sc, 3)
        windows = [(b["step"], b["simulated_at"][14:19], b["window_state"])
                   for b in bodies(self.bus, topics.window(RUN, "office-2"))]
        step1 = [w for w in windows if w[0] == 1]
        self.assertEqual(len(step1), 13)
        self.assertIn((1, "01:15", "closed"), step1)
        self.assertIn((1, "01:17", "open"), step1)
        self.assertIn((2, "02:00", "closed"), windows)
        card = bodies(self.bus, topics.card(RUN))
        self.assertEqual([(c["step"], c["simulated_at"][14:19], c["role"]) for c in card], [(1, "01:47", "professor")])
        self.assertEqual(twin.clocks[1]["data_messages"], 126 + 1 + 1)
        report = [b for b in bodies(self.bus, topics.actuators(RUN, "office-2")) if b["step"] == 1][0]
        self.assertEqual(report["window_state"], "open")
        rows = {(r["step"], r["room_id"]): r["window_state"] for r in read_log(path)}
        self.assertEqual((rows[("1", "office-2")], rows[("2", "office-2")]), ("open", "closed"))

    def test_without_acknowledgement_devices_keep_their_state(self):
        policy = lambda step, clock: [CommandSpec("classroom-1.vent", "on")] if step == 0 else []
        twin, outcome, _ = self.run_twin(scenario(), 5, policy, drop_acks={2, 3})
        self.assertEqual(outcome, "finished")
        self.assertEqual(len(twin.clocks), 5)
        states = [b["actuators"][1]["operating_state"] for b in bodies(self.bus, topics.actuators(RUN, "classroom-1"))]
        self.assertEqual(states, ["standby", "on", "on", "on", "on"])

    def test_stop(self):
        stop = threading.Event()

        def policy(step, clock):
            if step == 1:
                stop.set()
            return []

        twin, outcome, _ = self.run_twin(scenario(), 10, policy, stop=stop)
        self.assertEqual(outcome, "stopped")
        self.assertEqual(len(twin.clocks), 2)

    def test_pause_holds_between_steps_until_resumed(self):
        pacing = Pacing()
        clocks = []

        def policy(step, clock):
            clocks.append(step)
            if step == 1:
                pacing.pause()
            return [CommandSpec("office-1.ac", "on", 23.0)] if step == 1 else []

        thread, result = self.in_thread(steps=4, policy=policy, pacing=pacing)
        deadline = time.monotonic() + 5
        while len(clocks) < 2 and time.monotonic() < deadline:
            time.sleep(0.01)
        time.sleep(0.5)                      # five step times at 600x: the run must not move on
        self.assertEqual(clocks, [0, 1])
        self.assertTrue(pacing.paused)
        pacing.resume()
        thread.join(5)
        self.assertEqual(result["outcome"], "finished")
        self.assertEqual(clocks, [0, 1, 2, 3])
        reports = {b["step"]: b["actuators"][0] for b in bodies(self.bus, topics.actuators(RUN, "office-1"))}
        self.assertEqual(reports[2]["operating_state"], "on")       # the step's Commands applied before the pause

    def test_stop_ends_a_paused_run(self):
        pacing, stop = Pacing(), threading.Event()
        pacing.pause()
        thread, result = self.in_thread(steps=4, stop=stop, pacing=pacing)
        time.sleep(0.3)
        stop.set()
        pacing.wake()
        thread.join(5)
        self.assertEqual((result["outcome"], len(result["twin"].clocks)), ("stopped", 1))

    def test_fast_forward_skips_minutes_on_the_schedule(self):
        pacing = Pacing()
        pacing.fast_forward(540)                     # Monday 00:00-09:00 at once
        started = time.monotonic()
        twin, outcome, path = self.run_twin(MOCK, 543, speed_up=600, pacing=pacing)
        self.assertEqual(outcome, "finished")
        self.assertLess(time.monotonic() - started, 10)
        self.assertEqual([c["step"] for c in twin.clocks], [540, 541, 542])          # EcoTwin sees no skipped minute
        rows = {(r["step"], r["room_id"]): r for r in read_log(path)}
        self.assertEqual(len(rows), 543 * 9)                                          # the log has every minute
        self.assertEqual(rows[("479", "office-1")]["ac_state"], "standby")            # the schedule ran the devices
        self.assertEqual(rows[("500", "office-1")]["ac_state"], "on")
        reports = {b["step"]: b["actuators"][0] for b in bodies(self.bus, topics.actuators(RUN, "office-1"))}
        self.assertEqual(reports[540]["operating_state"], "on")                       # and left them as they were

    def test_fast_forward_ends_a_slow_step_at_once(self):
        pacing = Pacing()
        thread, result = self.in_thread(steps=3, speed_up=1, pacing=pacing)           # 60 s per step at 1x
        time.sleep(0.5)
        started = time.monotonic()
        pacing.fast_forward(3)
        thread.join(10)
        self.assertEqual(result["outcome"], "finished")
        self.assertLess(time.monotonic() - started, 5)
        self.assertEqual(len(result["twin"].clocks), 1)

    def test_same_scenario_same_readings(self):
        self.run_twin(scenario(), 3)
        first = bodies(self.bus, topics.telemetry(RUN, "office-3"))
        self.bus = InMemoryBus()
        self.run_twin(scenario(), 3)
        self.assertEqual(bodies(self.bus, topics.telemetry(RUN, "office-3")), first)


class BaselineRunTests(unittest.TestCase):
    def test_manual_behaviour_model_and_log(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "base.csv"
            self.assertEqual(baseline_run(MOCK, "base-test", path, steps=600), "finished")
            header = Path(path).read_text(encoding="utf-8").splitlines()[:5]
            rows = {(r["step"], r["room_id"]): r for r in read_log(path)}
        self.assertIn("# run_type: baseline", header)
        self.assertEqual(rows[("479", "office-1")]["ac_state"], "standby")
        self.assertEqual(rows[("480", "office-1")]["ac_state"], "on")
        self.assertEqual(rows[("480", "classroom-1")]["vent_state"], "on")


class StepEventsTests(unittest.TestCase):
    def test_change_and_change_back_within_a_second_is_no_change(self):
        events = StepEvents(scenario(event(0, 30, "window_open", "office-1"),
                                     event(0, 30, "window_close", "office-1"),
                                     event(1, 0, "window_open", "office-1")))
        self.assertEqual(events.window(0, "office-1"), ("closed", ()))
        self.assertEqual(events.window(1, "office-1"), ("open", ()))


class ServerTests(unittest.TestCase):
    def setUp(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        # Copy file contents only: copytree also copies folder attributes, and a read-only source
        # folder (OneDrive marks synced folders read-only on Windows) makes the cleanup fail.
        fixture = tmp / "fixtures" / "mock-w46"
        fixture.mkdir(parents=True)
        for source in (DEFAULT_DATA_DIR / "fixtures" / "mock-w46").iterdir():
            shutil.copyfile(source, fixture / source.name)
        self.data_dir = tmp
        self.bus = InMemoryBus()
        self.server = Server(self.bus, tmp, FAST, steps=3)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.thread.join, 5)
        self.addCleanup(self.server.stop)

    def statuses(self, request_id, until, timeout=10):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            found = [(b["state"], b["reason"]) for b in bodies(self.bus, topics.STATUS) if b["request_id"] == request_id]
            if until in [state for state, _ in found]:
                return found
            time.sleep(0.02)
        self.fail(f"no {until} status for {request_id}: {found}")

    def test_twin_run_through_run_control(self):
        FakeTwin(self.bus, "twin-1")
        self.bus.publish(topics.CONTROL, messages.control_start("r-1", "twin-1", "mock-w46", "twin", 600))
        self.assertEqual(self.statuses("r-1", "finished"), [("running", None), ("finished", None)])
        self.assertEqual(len(bodies(self.bus, topics.clock("twin-1"))), 3)
        self.assertTrue((self.data_dir / "generated" / "evaluation-logs" / "twin-1.csv").exists())

    def test_baseline_run_publishes_only_its_status(self):
        self.bus.publish(topics.CONTROL, messages.control_start("r-2", "base-1", "mock-w46", "baseline", None))
        self.assertEqual(self.statuses("r-2", "finished"), [("running", None), ("finished", None)])
        self.assertEqual([t for t, _ in self.bus.published if "/base-1/" in t], [])
        self.assertTrue((self.data_dir / "generated" / "evaluation-logs" / "base-1.csv").exists())

    def test_pause_resume_and_fast_forward_through_run_control(self):
        FakeTwin(self.bus, "twin-4")
        self.bus.publish(topics.CONTROL, messages.control_start("r-4", "twin-4", "mock-w46", "twin", 1))
        self.statuses("r-4", "running")
        self.bus.publish(topics.CONTROL, messages.control_pause("r-5", "twin-4"))
        self.assertEqual(self.statuses("r-5", "paused"), [("paused", None)])
        self.bus.publish(topics.CONTROL, messages.control_resume("r-6", "twin-4"))
        self.assertEqual(self.statuses("r-6", "running"), [("running", "resumed")])
        # At 1x the three steps would take three minutes; fast-forward skips them at once.
        self.bus.publish(topics.CONTROL, messages.control_fast_forward("r-7", "twin-4", 3))
        self.assertEqual(self.statuses("r-7", "running"), [("running", "fast_forward")])
        self.assertIn(("finished", None), self.statuses("r-4", "finished", timeout=10))
        self.assertLessEqual(len(bodies(self.bus, topics.clock("twin-4"))), 1)    # the rest was skipped

    def test_unknown_scenario_is_rejected(self):
        self.bus.publish(topics.CONTROL, messages.control_start("r-3", "twin-3", "w99", "twin", 600))
        self.assertEqual(self.statuses("r-3", "rejected"), [("rejected", "unknown_scenario")])


if __name__ == "__main__":
    unittest.main()
