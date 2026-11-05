"""Tests of the SIM_MODE=v1 free run without a broker (fake publish and sleep)."""

import csv
import tempfile
import unittest
from pathlib import Path

from free_run import EnergyMeters, free_run
from messaging import topics
from scenarios.loader import load_scenario

RUN = "free-test"
STEPS = 3
ROOMS = 9
DATA_PER_STEP = ROOMS * (12 + 1 + 1)       # 12 window, 1 telemetry, 1 actuator message per Room


class FreeRunTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.log = Path(cls.folder.name) / f"{RUN}.csv"
        cls.sent = []
        cls.sleeps = []
        cls.steps = free_run(load_scenario("mock-w46"), RUN, lambda t, b: cls.sent.append((t, b)),
                             cls.log, speed_up=600, steps=STEPS, sleep=cls.sleeps.append,
                             clock=lambda: 0.0)       # a frozen clock: every step takes no time

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def bodies(self, topic):
        return [body for t, body in self.sent if t == topic]

    def test_status_at_start_and_end(self):
        self.assertEqual(self.steps, STEPS)
        self.assertEqual(self.sent[0], (topics.STATUS, self.sent[0][1]))
        self.assertEqual(self.sent[0][1]["state"], "running")
        self.assertEqual(self.sent[-1][1]["state"], "finished")

    def test_every_step_ends_with_a_clock_that_counts_its_messages(self):
        clocks = self.bodies(topics.clock(RUN))
        self.assertEqual([c["step"] for c in clocks], list(range(STEPS)))
        self.assertTrue(all(c["data_messages"] == DATA_PER_STEP for c in clocks))
        self.assertEqual(len(self.sent), 2 + STEPS * (DATA_PER_STEP + 1))

    def test_message_ids_are_unique_and_ordered(self):
        ids = [body["message_id"] for _, body in self.sent if body["message_id"].startswith("m-")]
        self.assertEqual(ids, [f"m-{n:07d}" for n in range(1, len(ids) + 1)])

    def test_telemetry_carries_readings_not_the_truth(self):
        telemetry = self.bodies(topics.telemetry(RUN, "classroom-1"))
        self.assertEqual(len(telemetry), STEPS)
        first = telemetry[0]
        self.assertEqual(first["simulated_at"], "2026-11-09T00:01:00+03:00")
        samples = {s["quantity"]: s for s in first["samples"]}
        self.assertEqual(samples["co2_ppm"]["sensor_id"], "classroom-1.aq")
        self.assertEqual(samples["temperature_c"]["sensor_id"], "classroom-1.th")

        with self.log.open(encoding="utf-8") as file:
            truth = [r for r in csv.DictReader(line for line in file if not line.startswith("#"))
                     if r["room_id"] == "classroom-1" and r["step"] == "0"][0]
        true_t = float(truth["temperature_c"])
        reading_t = samples["temperature_c"]["value"]
        self.assertNotEqual(reading_t, true_t)                  # noisy and rounded
        self.assertAlmostEqual(reading_t, true_t, delta=0.5)    # but close

    def test_actuator_messages(self):
        office = self.bodies(topics.actuators(RUN, "office-1"))[0]
        self.assertEqual([a["actuator_id"] for a in office["actuators"]], ["office-1.ac", "office-1.purifier"])
        classroom = self.bodies(topics.actuators(RUN, "classroom-1"))[0]
        self.assertEqual([a["actuator_id"] for a in classroom["actuators"]],
                         ["classroom-1.ac", "classroom-1.vent", "classroom-1.purifier"])
        for actuator in classroom["actuators"]:
            self.assertIsInstance(actuator["energy_wh"], int)
            self.assertEqual(actuator["operating_state"], "standby")   # Monday 00:00

    def test_window_every_five_seconds(self):
        windows = self.bodies(topics.window(RUN, "office-2"))
        self.assertEqual(len(windows), 12 * STEPS)
        self.assertEqual(windows[1]["simulated_at"], "2026-11-09T00:00:05+03:00")

    def test_truth_is_written_to_the_evaluation_log(self):
        lines = self.log.read_text(encoding="utf-8").splitlines()
        self.assertIn("# run_type: free", lines)
        self.assertEqual(len(lines), 5 + 1 + STEPS * ROOMS)

    def test_each_step_waits_for_the_speed_up(self):
        self.assertEqual(self.sleeps, [60 / 600] * STEPS)


class FastForwardTests(unittest.TestCase):
    def test_steps_before_the_start_are_logged_but_not_published(self):
        with tempfile.TemporaryDirectory() as folder:
            log = Path(folder) / "ff.csv"
            sent, sleeps = [], []
            count = free_run(load_scenario("mock-w46"), RUN, lambda t, b: sent.append((t, b)), log,
                             speed_up=600, steps=3, publish_from_step=2, sleep=sleeps.append,
                             clock=lambda: 0.0)
            rows = len(log.read_text(encoding="utf-8").splitlines()) - 6
        self.assertEqual(count, 3)
        self.assertEqual(rows, 3 * ROOMS)                          # truth of every step
        clocks = [b["step"] for t, b in sent if t == topics.clock(RUN)]
        self.assertEqual(clocks, [2])                              # only step 2 published
        self.assertEqual(len(sleeps), 1)


class EnergyMeterTests(unittest.TestCase):
    def test_whole_watt_hours_add_up(self):
        meters = EnergyMeters()
        reported = [meters.read("office-1", {"ac": 0.4, "vent": None, "purifier": 0.0}) for _ in range(5)]
        self.assertEqual(sum(r["ac"] for r in reported), 2)        # int(2.0) of 5 x 0.4
        self.assertTrue(all(r["vent"] is None for r in reported))


if __name__ == "__main__":
    unittest.main()
