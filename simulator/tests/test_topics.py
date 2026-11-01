import unittest

from messaging import topics


class TopicTests(unittest.TestCase):
    def test_topics_follow_sdd_table_17(self):
        run = "twin-w46-a"
        self.assertEqual(topics.telemetry(run, "classroom-1"), "ecotwin/v1/twin-w46-a/telemetry/classroom-1")
        self.assertEqual(topics.actuators(run, "office-3"), "ecotwin/v1/twin-w46-a/actuators/office-3")
        self.assertEqual(topics.window(run, "head-office"), "ecotwin/v1/twin-w46-a/events/window/head-office")
        self.assertEqual(topics.card(run), "ecotwin/v1/twin-w46-a/events/card")
        self.assertEqual(topics.clock(run), "ecotwin/v1/twin-w46-a/clock")
        self.assertEqual(topics.clock_ack(run), "ecotwin/v1/twin-w46-a/clock/ack")
        self.assertEqual(
            topics.command(run, "classroom-1", "classroom-1.ac"),
            "ecotwin/v1/twin-w46-a/commands/classroom-1/classroom-1.ac",
        )
        self.assertEqual(topics.commands_subscription(run), "ecotwin/v1/twin-w46-a/commands/+/+")
        self.assertEqual(topics.CONTROL, "ecotwin/v1/control")
        self.assertEqual(topics.STATUS, "ecotwin/v1/status")

    def test_ids_that_would_break_a_topic_are_rejected(self):
        for bad in ("", "a/b", "room+", "run#", "x" * 65, None):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                topics.telemetry(bad, "classroom-1")
            with self.subTest(room=bad), self.assertRaises(ValueError):
                topics.telemetry("run-1", bad)

    def test_command_topic_round_trip(self):
        topic = topics.command("run-1", "office-2", "office-2.purifier")
        self.assertEqual(topics.parse_command(topic), ("run-1", "office-2", "office-2.purifier"))

    def test_other_topics_are_not_commands(self):
        for topic in (
            "ecotwin/v1/run-1/telemetry/office-2",
            "ecotwin/v1/run-1/commands/office-2",
            "ecotwin/v2/run-1/commands/office-2/office-2.ac",
            "ecotwin/v1/run-1/commands/office-2/+",
            "ecotwin/demo/commands/demo-room",
            None,
        ):
            with self.subTest(topic=topic):
                self.assertIsNone(topics.parse_command(topic))


if __name__ == "__main__":
    unittest.main()
