"""Run from data/generation:  python -m unittest discover -s tests"""

import csv
import tempfile
import unittest
from pathlib import Path

import numpy as np

from add_noise import MEASURED, add_noise
from sensor_noise import (CLASSROOM, CONTEXTS, OFFICE, QUANTITIES, RoomNoise, correlation_matrix,
                          datasheet_accuracy, noise_parameters, noise_spreads)

QUIET = {"temperature_c": 22.0, "relative_humidity_pct": 40.0, "co2_ppm": 800.0,
         "pm25_ugm3": 10.0, **dict.fromkeys(CONTEXTS, False)}


class SpreadTests(unittest.TestCase):
    def test_datasheet_accuracy_of_table_11(self):
        self.assertEqual(datasheet_accuracy("temperature_c", 22), 0.2)
        self.assertAlmostEqual(datasheet_accuracy("co2_ppm", 800), 70.0)
        self.assertAlmostEqual(datasheet_accuracy("co2_ppm", 1500), 95.0)
        self.assertEqual(datasheet_accuracy("pm25_ugm3", 50), 10.0)
        self.assertAlmostEqual(datasheet_accuracy("pm25_ugm3", 300), 30.0)

    def test_spreads_grow_with_context(self):
        quiet = noise_spreads(OFFICE, QUIET)
        np.testing.assert_allclose(quiet[0], OFFICE.share_of_accuracy * 0.2)
        busy = noise_spreads(OFFICE, {**QUIET, "occupied": True, "window_open": True})
        expected = quiet * np.array(OFFICE.context_factors["occupied"]) \
            * np.array(OFFICE.context_factors["window_open"])
        np.testing.assert_allclose(busy, expected)

    def test_correlation_matrices_are_valid(self):
        for params in (OFFICE, CLASSROOM):
            np.linalg.cholesky(correlation_matrix(params))

    def test_parameters_by_room(self):
        self.assertIs(noise_parameters("classroom-2"), CLASSROOM)
        self.assertIs(noise_parameters("office-4"), OFFICE)
        self.assertIs(noise_parameters("head-office"), OFFICE)


class ProcessTests(unittest.TestCase):
    STEPS = 200_000

    def run_constant(self, state, seed=1):
        noise = RoomNoise(OFFICE, np.random.default_rng(seed))
        return np.array([noise.next(state) for _ in range(self.STEPS)])

    def test_zero_mean_and_covariance_of_the_state(self):
        samples = self.run_constant(QUIET)
        spreads = noise_spreads(OFFICE, QUIET)
        # Compared relative to each spread, so small (T) and large (CO2) noise count alike.
        np.testing.assert_allclose(samples.mean(axis=0) / spreads, 0.0, atol=0.05)
        np.testing.assert_allclose(samples.std(axis=0), spreads, rtol=0.03)
        np.testing.assert_allclose(np.corrcoef(samples.T), correlation_matrix(OFFICE), atol=0.03)

    def test_lag_one_correlation_is_phi(self):
        samples = self.run_constant(QUIET)
        phi = np.exp(-1.0 / np.array(OFFICE.time_constant_min))
        for i, quantity in enumerate(QUANTITIES):
            with self.subTest(quantity=quantity):
                lag1 = np.corrcoef(samples[:-1, i], samples[1:, i])[0, 1]
                self.assertAlmostEqual(lag1, phi[i], delta=0.02)

    def test_spread_follows_the_previous_state(self):
        rng = np.random.default_rng(2)
        noise = RoomNoise(OFFICE, rng)
        quiet, windy = [], []
        for step in range(100_000):
            state = {**QUIET, "window_open": (step // 500) % 2 == 1}
            value = noise.next(state)
            previous_open = ((step - 1) // 500) % 2 == 1 if step > 0 else False
            (windy if previous_open else quiet).append(value[0])
        ratio = np.std(windy) / np.std(quiet)
        self.assertAlmostEqual(ratio, OFFICE.context_factors["window_open"][0], delta=0.15)

    def test_same_seed_same_noise(self):
        np.testing.assert_array_equal(self.run_constant(QUIET, seed=3)[:100],
                                      self.run_constant(QUIET, seed=3)[:100])


class AddNoiseTests(unittest.TestCase):
    HEADER = ["# schema_version: 1", "# run_id: base-test", "# scenario_id: mock-w46",
              "# seed: 4319", "# run_type: baseline"]
    COLUMNS = ["step", "simulated_at", "room_id", "temperature_c", "relative_humidity_pct",
               "co2_ppm", "pm25_ugm3", "window_state", "ground_truth_headcount", "ac_state",
               "ac_setpoint_c", "ac_energy_wh", "vent_state", "vent_energy_wh",
               "purifier_state", "purifier_energy_wh"]

    def write_log(self, folder):
        path = Path(folder) / "base-test.csv"
        rows = []
        for step in range(50):
            for room, vent in (("office-1", ""), ("classroom-1", "on")):
                rows.append([step, f"2026-11-09T00:{step + 1:02d}:00+03:00", room, "21.500", "40.00",
                             "405.0", "0.20", "closed", 3, "on", "22.0", "10.000", vent,
                             "5.000" if vent else "", "on", "0.667"])
        with path.open("w", encoding="utf-8", newline="") as file:
            file.write("\n".join(self.HEADER) + "\n")
            writer = csv.writer(file, lineterminator="\n")
            writer.writerow(self.COLUMNS)
            writer.writerows(rows)
        return path

    def test_output_keeps_the_log_and_adds_readings(self):
        with tempfile.TemporaryDirectory() as folder:
            log = self.write_log(folder)
            out = Path(folder) / "measured.csv"
            self.assertEqual(add_noise(log, out, seed=5), 100)
            lines = out.read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines[:5], self.HEADER)
        self.assertEqual(lines[5], "# noise_seed: 5")
        rows = list(csv.DictReader(lines[6:]))
        self.assertEqual(list(rows[0]), self.COLUMNS + MEASURED)
        for row in rows:
            co2 = row["measured_co2_ppm"]
            self.assertRegex(co2, r"^\d+$")                 # 1 ppm resolution
            self.assertGreaterEqual(int(co2), 400)          # clipped to the sensor range
            self.assertGreaterEqual(float(row["measured_pm25_ugm3"]), 0.0)
            self.assertRegex(row["measured_temperature_c"], r"^-?\d+\.\d$")

    def test_same_seed_same_file(self):
        with tempfile.TemporaryDirectory() as folder:
            log = self.write_log(folder)
            first, second = Path(folder) / "a.csv", Path(folder) / "b.csv"
            add_noise(log, first, seed=9)
            add_noise(log, second, seed=9)
            self.assertEqual(first.read_text(encoding="utf-8"), second.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
