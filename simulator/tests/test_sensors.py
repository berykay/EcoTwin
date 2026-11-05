"""Tests of the simulated sensors. Run from simulator/:  python -m unittest discover -s tests"""

import unittest

import numpy as np

from generators.sensors import (CLASSROOM, CONTEXTS, OFFICE, QUANTITIES, RoomNoise, RoomSensors,
                                correlation_matrix, datasheet_accuracy, noise_parameters,
                                noise_spreads)
from models.air import humidity_ratio_g_kg
from models.floor import RoomState, StepResult
from models.hvac import DeviceStates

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


class RoomSensorsTests(unittest.TestCase):
    def result(self, co2_ppm=405.0, pm25_ugm3=0.2):
        state = RoomState(air_c=21.5, mass_c=21.0, co2_ppm=co2_ppm, pm25_ugm3=pm25_ugm3,
                          humidity_g_kg=humidity_ratio_g_kg(40.0, 21.5))
        devices = DeviceStates(ac_on=True, ac_setpoint_c=22.0, vent_on=False, purifier_on=True)
        return StepResult(state, 3, False, devices, {"ac": 10.0, "vent": None, "purifier": 0.7})

    def test_readings_follow_table_11(self):
        sensors = RoomSensors("office-1", np.random.default_rng(5))
        for _ in range(200):
            readings = sensors.read(self.result())
            self.assertEqual(list(readings), list(QUANTITIES))
            self.assertIsInstance(readings["co2_ppm"], int)        # 1 ppm resolution
            self.assertGreaterEqual(readings["co2_ppm"], 400)      # sensor range
            self.assertGreaterEqual(readings["pm25_ugm3"], 0.0)
            self.assertEqual(readings["temperature_c"], round(readings["temperature_c"], 1))

    def test_readings_are_close_to_the_truth(self):
        sensors = RoomSensors("office-1", np.random.default_rng(6))
        readings = [sensors.read(self.result(co2_ppm=800.0, pm25_ugm3=10.0)) for _ in range(2000)]
        self.assertAlmostEqual(np.mean([r["temperature_c"] for r in readings]), 21.5, delta=0.05)
        self.assertAlmostEqual(np.mean([r["co2_ppm"] for r in readings]), 800.0, delta=5.0)


if __name__ == "__main__":
    unittest.main()
