import json
import time
import unittest
from datetime import datetime, timedelta, timezone

from messaging import messages, topics
from messaging.bus import InMemoryBus
from messaging.lockstep import Lockstep, Timeouts, attach
from tools.fake_twin import CommandSpec, FakeTwin

TZ = timezone(timedelta(hours=3))
T0 = datetime(2026, 11, 9, 0, 0, tzinfo=TZ)
RUN = "twin-1"
ACTUATORS = ("classroom-1.ac", "classroom-1.vent", "classroom-1.purifier", "office-1.ac")
FAST = Timeouts(ack_s=0.3, commands_s=0.15)


class Harness:
    """A simulator side (lockstep) and a fake EcoTwin on one in-memory bus."""

    def __init__(self, policy=None, drop_acks=(), duplicate_every=0, twin=True):
        self.bus = InMemoryBus(duplicate_every)
        self.lockstep = Lockstep(RUN, ACTUATORS, FAST)
        attach(self.bus, self.lockstep)
        self.twin = FakeTwin(self.bus, RUN, policy, drop_acks) if twin else None
        self.ids = messages.MessageIds()

    def step(self, k, min_step_s=0.0, before_clock=None):
        self.lockstep.begin_step(k)
        if before_clock:
            before_clock()
        self.bus.publish(topics.clock(RUN), messages.clock(RUN, self.ids.next(), k,
                                                           messages.step_end(T0, k), 600, 0))
        return self.lockstep.wait(min_step_s)

    def send_command(self, k, message_id, command_id, actuator_id, state, setpoint=None, issued_s=0):
        room_id = actuator_id.rsplit(".", 1)[0]
        issued = messages.step_end(T0, k) + timedelta(seconds=issued_s)
        self.bus.publish(topics.command(RUN, room_id, actuator_id),
                         messages.command(RUN, message_id, command_id, k, actuator_id, state, setpoint,
                                          "twin", issued))

    def send_ack(self, k, message_id, commands_sent):
        self.bus.publish(topics.clock_ack(RUN), messages.ack(RUN, message_id, k, commands_sent))


def ids(outcome):
    return [c.command_id for c in outcome.commands]


class LockstepTests(unittest.TestCase):
    def test_acknowledged_step_without_commands(self):
        outcome = Harness().step(1)
        self.assertTrue(outcome.acknowledged)
        self.assertEqual((outcome.commands, outcome.missing), ((), 0))

    def test_commands_are_applied_in_order_and_the_later_one_wins(self):
        policy = lambda step, clock: [CommandSpec("classroom-1.ac", "on", 21.0),
                                      CommandSpec("classroom-1.ac", "on", 23.0),
                                      CommandSpec("classroom-1.vent", "on")]
        outcome = Harness(policy).step(1)
        self.assertEqual(ids(outcome), ["cmd-00001-0", "cmd-00001-1", "cmd-00001-2"])
        self.assertEqual(outcome.commands[1].setpoint_c, 23.0)

    def test_commands_are_sorted_by_issued_at_then_message_id(self):
        h = Harness(twin=False)

        def send():
            h.send_command(1, "c-3", "late", "office-1.ac", "on", 22.0, issued_s=0)
            h.send_command(1, "c-2", "early", "office-1.ac", "standby", issued_s=-30)
            h.send_command(1, "c-1", "same-time", "classroom-1.ac", "on", 22.0, issued_s=0)
            h.send_ack(1, "a-1", 3)

        self.assertEqual(ids(h.step(1, before_clock=send)), ["early", "same-time", "late"])

    def test_missing_command_means_none_is_applied(self):
        h = Harness(twin=False)

        def send():
            h.send_command(1, "c-1", "x", "office-1.ac", "on", 22.0)
            h.send_ack(1, "a-1", 2)

        started = time.monotonic()
        outcome = h.step(1, before_clock=send)
        self.assertGreaterEqual(time.monotonic() - started, FAST.commands_s)
        self.assertTrue(outcome.acknowledged)
        self.assertEqual((outcome.commands, outcome.missing), ((), 1))

    def test_resent_command_is_applied_in_a_later_step(self):
        h = Harness(twin=False)
        h.step(1, before_clock=lambda: (h.send_command(1, "c-1", "x", "office-1.ac", "on", 22.0),
                                        h.send_ack(1, "a-1", 2)))
        outcome = h.step(2, before_clock=lambda: (h.send_command(2, "c-2", "x", "office-1.ac", "on", 22.0),
                                                  h.send_ack(2, "a-2", 1)))
        self.assertEqual(ids(outcome), ["x"])

    def test_applied_command_is_not_applied_twice_and_its_id_cannot_change_meaning(self):
        h = Harness(twin=False)
        h.step(1, before_clock=lambda: (h.send_command(1, "c-1", "x", "office-1.ac", "on", 22.0),
                                        h.send_ack(1, "a-1", 1)))
        outcome = h.step(2, before_clock=lambda: (h.send_command(2, "c-2", "x", "office-1.ac", "on", 22.0),
                                                  h.send_command(2, "c-3", "x", "office-1.ac", "standby"),
                                                  h.send_ack(2, "a-2", 2)))
        self.assertEqual(outcome.commands, ())
        self.assertEqual(sorted(reason for _, reason in outcome.rejected),
                         ["already_applied", "conflicting_command_id"])

    def test_invalid_commands_count_but_are_not_applied(self):
        policy = lambda step, clock: [CommandSpec("office-9.ac", "on", 22.0),
                                      CommandSpec("office-1.ac", "on", 35.0),
                                      CommandSpec("office-1.ac", "on", 16.0)]
        outcome = Harness(policy).step(1)
        self.assertEqual(ids(outcome), ["cmd-00001-2"])
        self.assertEqual(sorted(reason for _, reason in outcome.rejected),
                         ["setpoint_out_of_range", "unknown_actuator"])

    def test_qos1_duplicates_are_ignored(self):
        policy = lambda step, clock: [CommandSpec("office-1.ac", "on", 22.0)]
        h = Harness(policy, duplicate_every=1)
        outcome = h.step(1)
        self.assertEqual(ids(outcome), ["cmd-00001-0"])
        self.assertEqual(len(h.twin.clocks), 1)

    def test_late_messages_of_an_earlier_step_are_ignored(self):
        h = Harness(twin=False)
        h.step(1, before_clock=lambda: h.send_ack(1, "a-1", 0))
        outcome = h.step(2, before_clock=lambda: (h.send_command(1, "c-9", "old", "office-1.ac", "on", 22.0),
                                                  h.send_ack(1, "a-9", 1), h.send_ack(2, "a-2", 0)))
        self.assertTrue(outcome.acknowledged)
        self.assertEqual(outcome.commands, ())

    def test_no_acknowledgement_disconnects_and_later_steps_do_not_slow_down(self):
        h = Harness(drop_acks={2, 3})
        self.assertTrue(h.step(1).acknowledged)
        started = time.monotonic()
        outcome = h.step(2, min_step_s=0.05)
        self.assertGreaterEqual(time.monotonic() - started, FAST.ack_s)
        self.assertFalse(outcome.acknowledged)
        self.assertFalse(h.lockstep.connected)
        started = time.monotonic()
        self.assertFalse(h.step(3, min_step_s=0.05).acknowledged)
        self.assertLess(time.monotonic() - started, FAST.ack_s)
        self.assertTrue(h.step(4, min_step_s=0.05).acknowledged)
        self.assertTrue(h.lockstep.connected)

    def test_step_lasts_at_least_its_minimum_time(self):
        started = time.monotonic()
        Harness().step(1, min_step_s=0.2)
        # time.monotonic() ticks every ~15.6 ms on Windows before Python 3.13 while time.sleep()
        # is precise, so the measured step can come out one tick short of the real one.
        tick = time.get_clock_info("monotonic").resolution
        self.assertGreaterEqual(time.monotonic() - started, 0.2 - tick)

    def test_messages_of_another_run_are_ignored(self):
        h = Harness(twin=False)
        h.lockstep.begin_step(1)
        other = messages.parse_ack(json.dumps(messages.ack("twin-2", "a-1", 1, 0)))
        self.assertEqual(h.lockstep.on_ack(other), "ignored")

    def test_command_whose_topic_and_body_differ_is_dropped(self):
        h = Harness(twin=False)

        def send():
            body = messages.command(RUN, "c-1", "x", 1, "office-1.ac", "on", 22.0, "twin", messages.step_end(T0, 1))
            h.bus.publish(topics.command(RUN, "classroom-1", "classroom-1.ac"), body)
            h.send_ack(1, "a-1", 1)

        outcome = h.step(1, before_clock=send)
        self.assertEqual((outcome.commands, outcome.missing), ((), 1))


class FakeTwinTests(unittest.TestCase):
    def test_counts_data_messages_per_step(self):
        bus = InMemoryBus(duplicate_every=3)
        twin = FakeTwin(bus, RUN)
        frame = messages.StepFrame(5, (messages.RoomFrame("office-1", (("office-1.th", "temperature_c", 20.0),),
                                                          (messages.ActuatorReport("office-1.ac", "standby", 22.0, 0),),
                                                          "closed"),))
        for topic, body in messages.build_step(RUN, messages.MessageIds(), T0, frame, 600):
            bus.publish(topic, body)
        self.assertEqual(twin.data_messages[5], twin.clocks[0]["data_messages"])
        self.assertEqual(twin.data_messages[5], 14)


if __name__ == "__main__":
    unittest.main()
