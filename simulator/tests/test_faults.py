"""Sensor malfunctions: the fault model, the sensors applying it, the loader and the Poisson generator."""

import random
import shutil
import statistics
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from generators.sensors import QUANTITIES, RoomSensors
from models.faults import (SENSOR_DROPOUT, SENSOR_SPIKE, SPIKE_VALUES, STUCK_SENSOR, Fault, active_fault,
                           faults_of_room)
from scenarios.loader import ScenarioError, load_scenario
from tools.make_mock_scenario import FAULT_TYPES, poisson_faults

ANKARA = timezone(timedelta(hours=3))
T0 = datetime(2026, 11, 9, tzinfo=ANKARA)
TRUE = {"temperature_c": 21.4, "relative_humidity_pct": 41.2, "co2_ppm": 812.6, "pm25_ugm3": 7.3}
MOCK = Path(__file__).resolve().parents[2] / "data" / "fixtures" / "mock-w46"


def minutes(n):
    return T0 + timedelta(minutes=n)


class FaultModelTests(unittest.TestCase):
    def test_active_window_and_dropout_wins(self):
        faults = [Fault(SENSOR_SPIKE, "office-1.aq", minutes(10), minutes(12)),
                  Fault(SENSOR_DROPOUT, "office-1.aq", minutes(11), minutes(30))]
        self.assertIsNone(active_fault(faults, "office-1.aq", minutes(9)))
        self.assertEqual(active_fault(faults, "office-1.aq", minutes(10)), SENSOR_SPIKE)    # start included
        self.assertEqual(active_fault(faults, "office-1.aq", minutes(11)), SENSOR_DROPOUT)  # dropout wins
        self.assertIsNone(active_fault(faults, "office-1.aq", minutes(30)))                 # end excluded
        self.assertIsNone(active_fault(faults, "office-1.th", minutes(11)))

    def test_a_stuck_sensor_hides_a_spike_and_a_dropout_hides_both(self):
        faults = [Fault(STUCK_SENSOR, "office-1.th", minutes(10), minutes(40)),
                  Fault(SENSOR_SPIKE, "office-1.th", minutes(12), minutes(14)),
                  Fault(SENSOR_DROPOUT, "office-1.th", minutes(13), minutes(15))]
        self.assertEqual(active_fault(faults, "office-1.th", minutes(12)), STUCK_SENSOR)
        self.assertEqual(active_fault(faults, "office-1.th", minutes(13)), SENSOR_DROPOUT)

    def test_faults_of_room(self):
        faults = [Fault(SENSOR_SPIKE, "office-1.aq", minutes(1), minutes(2)),
                  Fault(SENSOR_SPIKE, "office-10.th", minutes(1), minutes(2))]
        self.assertEqual(faults_of_room(faults, "office-1"), faults[:1])


class FaultySensorTests(unittest.TestCase):
    FAULTS = [Fault(SENSOR_SPIKE, "office-1.th", minutes(5), minutes(7)),
              Fault(SENSOR_DROPOUT, "office-1.aq", minutes(20), minutes(40))]

    def readings(self, faults):
        sensors = RoomSensors("office-1", seed=3, faults=faults)
        return [sensors.read(TRUE, at=minutes(step + 1)) for step in range(60)]

    def test_spike_dropout_and_unaffected_readings(self):
        healthy, faulty = self.readings([]), self.readings(self.FAULTS)
        for step, (good, bad) in enumerate(zip(healthy, faulty)):
            at = step + 1
            if 5 <= at < 7:        # .th spikes: impossible values; .aq unaffected
                self.assertEqual({q: v for _, q, v in bad if q in ("temperature_c", "relative_humidity_pct")},
                                 {"temperature_c": SPIKE_VALUES["temperature_c"],
                                  "relative_humidity_pct": SPIKE_VALUES["relative_humidity_pct"]})
                self.assertEqual(bad[2:], good[2:])
            elif 20 <= at < 40:    # .aq silent: only the .th samples are left
                self.assertEqual([q for _, q, _ in bad], ["temperature_c", "relative_humidity_pct"])
                self.assertEqual(bad, good[:2])
            else:                  # the noise kept running: readings equal the healthy sensor's
                self.assertEqual(bad, good, at)

    def test_a_stuck_sensor_repeats_the_readings_of_the_first_fault_step(self):
        stuck = [Fault(STUCK_SENSOR, "office-1.aq", minutes(10), minutes(40))]
        healthy, faulty = self.readings([]), self.readings(stuck)
        first = healthy[9]                                   # the reading at minute 10
        # A healthy sensor moves over these 30 min, so a frozen one is noticeable (UR-PM-08).
        self.assertGreater(len({r[2:] for r in healthy[9:39]}), 1)
        for step, (good, bad) in enumerate(zip(healthy, faulty)):
            at = step + 1
            if 10 <= at < 40:      # both quantities of .aq frozen, .th unaffected
                self.assertEqual(bad[:2], good[:2])
                self.assertEqual(bad[2:], first[2:], at)
            else:                  # before and after: the healthy readings
                self.assertEqual(bad, good, at)

    def test_a_stuck_sensor_stays_stuck_across_a_dropout_and_hides_a_spike(self):
        faults = [Fault(STUCK_SENSOR, "office-1.th", minutes(10), minutes(40)),
                  Fault(SENSOR_DROPOUT, "office-1.th", minutes(15), minutes(20)),
                  Fault(SENSOR_SPIKE, "office-1.th", minutes(25), minutes(27))]
        healthy, faulty = self.readings([]), self.readings(faults)
        for step in range(9, 39):
            at = step + 1
            if 15 <= at < 20:
                self.assertEqual([q for _, q, _ in faulty[step]], ["co2_ppm", "pm25_ugm3"])
            else:
                self.assertEqual(faulty[step][:2], healthy[9][:2], at)

    def test_without_a_time_no_fault_is_applied(self):
        sensors = RoomSensors("office-1", seed=3, faults=self.FAULTS)
        self.assertEqual([q for _, q, _ in sensors.read(TRUE)], list(QUANTITIES))


class LoaderTests(unittest.TestCase):
    def copy_of_mock(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        target = Path(folder.name) / "fixtures" / "mock-w46"
        shutil.copytree(MOCK, target)
        return Path(folder.name), target / "faults.yaml"

    def test_mock_scenario_has_every_kind(self):
        faults = load_scenario("mock-w46").faults
        kinds = {f.type for f in faults}
        self.assertEqual(kinds, {SENSOR_SPIKE, SENSOR_DROPOUT, STUCK_SENSOR})
        self.assertTrue(all(f.start < f.end for f in faults))

    def test_without_faults_file_there_are_none(self):
        data_dir, path = self.copy_of_mock()
        path.unlink()
        self.assertEqual(load_scenario("mock-w46", data_dir).faults, ())

    def test_bad_faults_are_reported(self):
        cases = {
            "type: melted": "type must be one of",
            "target: office-1.xx": "target must be a sensor id",
            "end: '2026-11-09T00:00:00+03:00'": "end must be after start",
        }
        for change, message in cases.items():
            data_dir, path = self.copy_of_mock()
            key = change.split(":")[0]
            fault = {"type": "sensor_spike", "target": "office-1.aq",
                     "start": "'2026-11-09T01:00:00+03:00'", "end": "'2026-11-09T01:02:00+03:00'"}
            fault[key] = change.split(": ", 1)[1]
            path.write_text("faults:\n- " + "\n  ".join(f"{k}: {v}" for k, v in fault.items()) + "\n",
                            encoding="utf-8")
            with self.subTest(change=change), self.assertRaisesRegex(ScenarioError, message):
                load_scenario("mock-w46", data_dir)


class PoissonTests(unittest.TestCase):
    def test_gaps_are_exponential_with_the_configured_mean(self):
        end = T0 + timedelta(days=365)
        faults = poisson_faults(random.Random(1), "sensor_spike", "office-1.aq", T0, end)
        gaps_h = [(b["start"] - a["end"]).total_seconds() / 3600 for a, b in zip(faults, faults[1:])]
        mean_gap, (shortest, longest) = FAULT_TYPES["sensor_spike"]
        self.assertAlmostEqual(statistics.fmean(gaps_h), mean_gap, delta=0.05 * mean_gap)
        # Exponential: the standard deviation equals the mean.
        self.assertAlmostEqual(statistics.pstdev(gaps_h), mean_gap, delta=0.1 * mean_gap)
        durations = {(f["end"] - f["start"]).total_seconds() / 60 for f in faults}
        self.assertTrue(all(shortest <= m <= longest for m in durations))

    def test_same_seed_same_faults(self):
        end = T0 + timedelta(days=7)
        first = poisson_faults(random.Random("x"), "sensor_dropout", "office-1.th", T0, end)
        second = poisson_faults(random.Random("x"), "sensor_dropout", "office-1.th", T0, end)
        self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()
