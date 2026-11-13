import json
import re
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from messaging import messages, topics
from messaging.messages import ActuatorReport, CardRead, MessageError, MessageIds, RoomFrame, StepFrame

CONTRACT = Path(__file__).resolve().parents[2] / "docs" / "contracts" / "simulator-v1.md"
TZ = timezone(timedelta(hours=3))
T0 = datetime(2026, 11, 9, 0, 0, tzinfo=TZ)
RUN = "twin-w46-a"
ROOMS = ["head-office"] + [f"office-{n}" for n in range(1, 7)] + ["classroom-1", "classroom-2"]


def contract_examples():
    """Every JSON object in the json code blocks of the contract, in order."""
    text = CONTRACT.read_text(encoding="utf-8")
    objects, decoder = [], json.JSONDecoder()
    for block in re.findall(r"```json\n(.*?)```", text, re.S):
        position = 0
        while True:
            position = len(block) - len(block[position:].lstrip())
            if position >= len(block):
                break
            obj, end = decoder.raw_decode(block, position)
            objects.append(obj)
            block = block[end:]
            position = 0
    return objects


def room_frame(room_id, start="closed", changes=()):
    return RoomFrame(
        room_id=room_id,
        samples=((f"{room_id}.th", "temperature_c", 21.0), (f"{room_id}.aq", "co2_ppm", 600)),
        reports=(ActuatorReport(f"{room_id}.ac", "standby", 22.0, 0),),
        window_at_start=start,
        window_changes=tuple(changes),
    )


class ContractExampleTests(unittest.TestCase):
    """The builders reproduce the example payloads of the contract exactly."""

    @classmethod
    def setUpClass(cls):
        if not CONTRACT.exists():
            raise unittest.SkipTest("contract not found next to the simulator")
        cls.examples = contract_examples()

    def example(self, **match):
        found = [e for e in self.examples if all(e.get(k) == v for k, v in match.items())]
        self.assertEqual(len(found), 1, match)
        return found[0]

    def test_telemetry(self):
        samples = [("classroom-1.th", "temperature_c", 21.4), ("classroom-1.th", "relative_humidity_pct", 41.8),
                   ("classroom-1.aq", "co2_ppm", 812), ("classroom-1.aq", "pm25_ugm3", 7.3)]
        body = messages.telemetry(RUN, "m-0068745", "classroom-1", 541, messages.step_end(T0, 541), samples)
        self.assertEqual(body, self.example(message_id="m-0068745"))

    def test_actuators(self):
        reports = [
            ActuatorReport("classroom-1.ac", "on", 22.0, 31, "6f1c2d0e-8a41-4c2b-9d0e-3b7a5c9e1f20"),
            ActuatorReport("classroom-1.vent", "standby", None, 0),
            ActuatorReport("classroom-1.purifier", "standby", None, 0),
        ]
        body = messages.actuators(RUN, "m-0068746", "classroom-1", 541, messages.step_end(T0, 541),
                                  "closed", reports)
        self.assertEqual(body, self.example(message_id="m-0068746"))

    def test_window_and_card(self):
        at = messages.step_start(T0, 541) + timedelta(seconds=35)
        self.assertEqual(messages.window(RUN, "m-0068640", "classroom-1", 541, at, "open"),
                         self.example(message_id="m-0068640"))
        at = messages.step_start(T0, 540) + timedelta(seconds=47)
        self.assertEqual(messages.card(RUN, "m-0068610", 540, at, "student", "p-7f3a91"),
                         self.example(message_id="m-0068610"))

    def test_clock_and_ack(self):
        self.assertEqual(messages.clock(RUN, "m-0068763", 541, messages.step_end(T0, 541), 600, 126),
                         self.example(message_id="m-0068763"))
        self.assertEqual(messages.ack(RUN, "a-0000541", 541, 1), self.example(message_id="a-0000541"))

    def test_command(self):
        body = messages.command(RUN, "c-0001207", "6f1c2d0e-8a41-4c2b-9d0e-3b7a5c9e1f20", 541,
                                "classroom-1.ac", "on", 22.0, "twin", messages.step_end(T0, 541))
        self.assertEqual(body, self.example(message_id="c-0001207"))

    def test_run_control_and_status(self):
        self.assertEqual(messages.control_start("r-0003", RUN, "mock-w46", "twin", 600),
                         self.example(request_id="r-0003", action="start"))
        self.assertEqual(messages.control_stop("r-0004", RUN), self.example(request_id="r-0004"))
        self.assertEqual(messages.status(RUN, "s-0000001", "r-0003", "running"),
                         self.example(message_id="s-0000001"))

    def test_ecotwin_examples_parse(self):
        ack = messages.parse_ack(json.dumps(self.example(message_id="a-0000541")))
        self.assertEqual((ack.step, ack.commands_sent), (541, 1))
        command = messages.parse_command(json.dumps(self.example(message_id="c-0001207")),
                                         topics.command(RUN, "classroom-1", "classroom-1.ac"))
        self.assertEqual((command.actuator_id, command.setpoint_c), ("classroom-1.ac", 22.0))
        start = messages.parse_control(json.dumps(self.example(request_id="r-0003", action="start")))
        self.assertEqual((start.run_type, start.speed_up), ("twin", 600))


class BuildStepTests(unittest.TestCase):
    def build(self, rooms, cards=(), step=541):
        return messages.build_step(RUN, MessageIds(), T0, StepFrame(step, tuple(rooms), tuple(cards)), 600)

    def test_nine_rooms_without_events_give_126_data_messages(self):
        out = self.build([room_frame(r) for r in ROOMS])
        topic, clock = out[-1]
        self.assertEqual(topic, topics.clock(RUN))
        self.assertEqual(clock["data_messages"], 126)
        self.assertEqual(len(out), 127)
        self.assertEqual([b["message_id"] for _, b in out], [f"m-{n:07d}" for n in range(1, 128)])

    def test_window_repeats_every_5_seconds_and_data_ends_the_step(self):
        out = self.build([room_frame("office-1")])
        windows = [b for t, b in out if t == topics.window(RUN, "office-1")]
        self.assertEqual([b["simulated_at"][11:19] for b in windows],
                         [f"09:01:{s:02d}" for s in range(0, 60, 5)])
        self.assertTrue(all(b["step"] == 541 for b in windows))
        for topic in (topics.telemetry(RUN, "office-1"), topics.actuators(RUN, "office-1")):
            body = dict(out)[topic]
            self.assertEqual(body["simulated_at"], "2026-11-09T09:02:00+03:00")
        self.assertEqual(out[-1][1]["simulated_at"], "2026-11-09T09:02:00+03:00")

    def test_change_between_repeats_adds_one_message(self):
        out = self.build([room_frame("office-1", "closed", [(17, "open")])])
        windows = [(b["simulated_at"][17:19], b["window_state"]) for t, b in out if "/events/window/" in t]
        self.assertEqual(len(windows), 13)
        self.assertIn(("15", "closed"), windows)
        self.assertIn(("17", "open"), windows)
        self.assertIn(("20", "open"), windows)
        self.assertEqual(dict(out)[topics.actuators(RUN, "office-1")]["window_state"], "open")

    def test_change_on_a_repeat_second_is_one_message(self):
        out = self.build([room_frame("office-1", "open", [(20, "closed")])])
        windows = [(b["simulated_at"][17:19], b["window_state"]) for t, b in out if "/events/window/" in t]
        self.assertEqual(len(windows), 12)
        self.assertIn(("20", "closed"), windows)
        self.assertIn(("15", "open"), windows)

    def test_card_reads_are_counted_and_ordered_by_time(self):
        out = self.build([room_frame("office-1")], [CardRead(47, "professor", "p-3f9a1c")])
        self.assertEqual(out[-1][1]["data_messages"], 12 + 1 + 2)
        events = [b["simulated_at"][17:19] for t, b in out if "/events/" in t]
        self.assertEqual(events, sorted(events))
        card = dict(out)[topics.card(RUN)]
        self.assertEqual((card["role"], card["pseudonym"], card["step"]), ("professor", "p-3f9a1c", 541))
        self.assertNotIn("room_id", card)

    def test_invalid_frames_are_refused(self):
        for changes in ([(0, "open")], [(60, "open")], [(30, "open"), (20, "closed")], [(10, "ajar")]):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.build([room_frame("office-1", "closed", changes)])
        with self.assertRaises(ValueError):
            self.build([room_frame("office-1")], [CardRead(60, "student", "p-1")])
        with self.assertRaises(ValueError):
            messages.iso(datetime(2026, 11, 9))


class ParserTests(unittest.TestCase):
    def ack(self, **changes):
        body = messages.ack(RUN, "a-1", 3, 0)
        body.update(changes)
        return json.dumps(body)

    def command(self, topic=None, **changes):
        body = messages.command(RUN, "c-1", "cmd-1", 3, "office-2.ac", "on", 23.0, "override",
                                messages.step_end(T0, 3))
        body.update(changes)
        return messages.parse_command(json.dumps(body), topic or topics.command(RUN, "office-2", "office-2.ac"))

    def test_ack(self):
        self.assertEqual(messages.parse_ack(self.ack()), messages.Ack(RUN, "a-1", 3, 0))
        for bad in (dict(commands_sent=-1), dict(commands_sent=True), dict(step="3"),
                    dict(schema_version=2), dict(run_id="a/b")):
            with self.subTest(bad=bad), self.assertRaises(MessageError):
                messages.parse_ack(self.ack(**bad))
        for payload in (b"not json", b"[1]", b"x" * 20000, None):
            with self.subTest(payload=payload), self.assertRaises(MessageError):
                messages.parse_ack(payload)

    def test_command(self):
        command = self.command()
        self.assertEqual((command.operating_state, command.setpoint_c, command.source),
                         ("on", 23.0, "override"))
        self.assertEqual(self.command(issued_at="2026-11-09T00:04:00Z").issued_at.utcoffset(), timedelta(0))
        self.assertIsNone(self.command(setpoint_c=None).setpoint_c)

    def test_command_must_match_its_topic(self):
        for topic in (topics.command(RUN, "office-3", "office-2.ac"), topics.command(RUN, "office-2", "office-2.purifier"),
                      topics.command("other-run", "office-2", "office-2.ac"), topics.clock(RUN)):
            with self.subTest(topic=topic), self.assertRaises(MessageError):
                self.command(topic)

    def test_invalid_commands(self):
        purifier = topics.command(RUN, "office-2", "office-2.purifier")
        cases = [dict(setpoint_c="23"), dict(setpoint_c=True), dict(setpoint_c=float("nan")),
                 dict(operating_state="off"), dict(source="ai"), dict(issued_at="2026-11-09T00:04:00"),
                 dict(command_id="")]
        for changes in cases:
            with self.subTest(changes=changes), self.assertRaises(MessageError):
                self.command(**changes)
        with self.assertRaises(MessageError):
            self.command(purifier, actuator_id="office-2.purifier")  # setpoint on a purifier

    def test_control(self):
        baseline = messages.parse_control(json.dumps(messages.control_start("r-1", "base-1", "mock-w46", "baseline", None)))
        self.assertIsNone(baseline.speed_up)
        stop = messages.parse_control(json.dumps(messages.control_stop("r-2", "base-1")))
        self.assertEqual((stop.action, stop.run_id, stop.scenario_id), ("stop", "base-1", None))

    def test_invalid_control_keeps_request_id(self):
        for speed in (0, 601, None, 1.5):
            body = messages.control_start("r-9", "twin-1", "mock-w46", "twin", speed)
            with self.subTest(speed=speed), self.assertRaises(MessageError) as caught:
                messages.parse_control(json.dumps(body))
            self.assertEqual((caught.exception.request_id, caught.exception.run_id), ("r-9", "twin-1"))
        with self.assertRaises(MessageError) as caught:
            messages.parse_control(json.dumps({"schema_version": 1, "action": "start"}))
        self.assertIsNone(caught.exception.request_id)


if __name__ == "__main__":
    unittest.main()
