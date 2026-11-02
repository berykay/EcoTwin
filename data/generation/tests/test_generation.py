"""Run from data/generation:  python -m unittest discover -s tests"""

import csv
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

import numpy as np

import gmm
import timeseries
from comfort import clothing_clo, comfort_score, pmv, ppd
from generate import SAMPLE_COLUMNS, SERIES_COLUMNS, sample_rows, series_rows, write_csv
from rooms import ROOMS, VARIABLES, component

COMFORTABLE_AT_LEAST = 70.0
UNCOMFORTABLE_AT_MOST = 50.0


class ComfortTest(unittest.TestCase):
    def test_pmv_matches_iso_7730_table_d1(self):
        # ISO 7730 Annex D, Table D.1, rows 1 and 2.
        cool = pmv(22.0, 60.0, 0.5, air_speed_m_s=0.1, metabolic_rate_met=1.2)
        warm = pmv(27.0, 60.0, 0.5, air_speed_m_s=0.1, metabolic_rate_met=1.2)
        self.assertAlmostEqual(cool, -0.75, delta=0.05)
        self.assertAlmostEqual(warm, 0.77, delta=0.05)
        self.assertAlmostEqual(ppd(cool), 17.0, delta=1.0)

    def test_ppd_is_five_percent_at_neutral(self):
        self.assertAlmostEqual(ppd(0.0), 5.0)

    def test_clothing_model_is_continuous_and_bounded(self):
        self.assertEqual(clothing_clo(-10.0), 1.0)
        self.assertEqual(clothing_clo(30.0), 0.46)
        for edge in (-5.0, 5.0, 26.0):
            self.assertAlmostEqual(clothing_clo(edge - 1e-9), clothing_clo(edge), delta=0.01)

    def test_score_is_high_when_comfortable_and_zero_when_air_is_bad(self):
        good = dict(outdoor_temperature_c=2.0, temperature_c=24.0,
                    relative_humidity_pct=40.0, co2_ppm=600.0, pm25_ugm3=10.0)
        self.assertGreater(comfort_score(**good), 90.0)
        self.assertEqual(comfort_score(**{**good, "co2_ppm": 2000.0}), 0.0)
        self.assertEqual(comfort_score(**{**good, "pm25_ugm3": 75.0}), 0.0)

    def test_score_falls_when_too_warm_or_too_cold(self):
        base = dict(outdoor_temperature_c=2.0, relative_humidity_pct=40.0,
                    co2_ppm=600.0, pm25_ugm3=10.0)
        ideal = comfort_score(temperature_c=24.0, **base)
        self.assertLess(comfort_score(temperature_c=19.0, **base), ideal)
        self.assertLess(comfort_score(temperature_c=29.0, **base), ideal)


class RoomDefinitionTest(unittest.TestCase):
    def test_all_rooms_of_the_floor_exist(self):
        expected = {"head-office", "classroom-1", "classroom-2",
                    *(f"office-{n}" for n in range(1, 7))}
        self.assertEqual(set(ROOMS), expected)

    def test_components_are_complete_and_valid(self):
        for room_id, components in ROOMS.items():
            for c in components:
                with self.subTest(room=room_id, component=c.name):
                    self.assertEqual(set(c.mean), set(VARIABLES))
                    self.assertEqual(set(c.std), set(VARIABLES))
                    self.assertGreater(c.weight, 0)
                    self.assertIn(c.season, {"winter", "summer", "transition"})
                    for pair in c.correlations:
                        self.assertTrue(set(pair) <= set(VARIABLES))
                    # Cholesky only succeeds for a valid (positive definite) covariance.
                    np.linalg.cholesky(gmm.covariance(c))

    def test_comfort_score_agrees_with_what_each_component_intends(self):
        """The hand check: comfortable situations must score high, others low."""
        for room_id, components in ROOMS.items():
            for c in components:
                if not c.occupied:
                    continue  # nobody in the room, so comfort is not checked
                score = comfort_score(**c.mean)
                with self.subTest(room=room_id, component=c.name, score=round(score, 1)):
                    if c.comfortable:
                        self.assertGreaterEqual(score, COMFORTABLE_AT_LEAST)
                    else:
                        self.assertLessEqual(score, UNCOMFORTABLE_AT_MOST)


class SamplingTest(unittest.TestCase):
    # Two simple components, far from the sensor limits.
    WARM = component("warm", "summer", 3.0, True, {("temperature_c", "co2_ppm"): 0.5},
                     (30, 2), (25, 1), (50, 5), (800, 100), (10, 2))
    COLD = component("cold", "winter", 1.0, True, {},
                     (0, 2), (21, 1), (35, 5), (600, 50), (20, 2))

    def test_same_seed_gives_same_data(self):
        first = gmm.sample([self.WARM, self.COLD], 500, np.random.default_rng(1))
        second = gmm.sample([self.WARM, self.COLD], 500, np.random.default_rng(1))
        np.testing.assert_array_equal(first[0], second[0])
        np.testing.assert_array_equal(first[1], second[1])

    def test_components_are_picked_by_weight(self):
        picks, _ = gmm.sample([self.WARM, self.COLD], 20000, np.random.default_rng(2))
        self.assertAlmostEqual(np.mean(picks == 0), 0.75, delta=0.02)

    def test_samples_follow_mean_and_correlation_of_their_component(self):
        picks, values = gmm.sample([self.WARM, self.COLD], 20000, np.random.default_rng(3))
        warm = values[picks == 0]
        for column, name in enumerate(VARIABLES):
            self.assertAlmostEqual(warm[:, column].mean(), self.WARM.mean[name],
                                   delta=0.1 * self.WARM.std[name])
        t, co2 = VARIABLES.index("temperature_c"), VARIABLES.index("co2_ppm")
        self.assertAlmostEqual(np.corrcoef(warm[:, t], warm[:, co2])[0, 1], 0.5, delta=0.05)

    def test_values_stay_in_sensor_range_and_resolution(self):
        for room_id, components in ROOMS.items():
            _, values = gmm.sample(components, 2000, np.random.default_rng(4))
            for column, name in enumerate(VARIABLES):
                lowest, highest, decimals = gmm.SENSOR_LIMITS[name]
                with self.subTest(room=room_id, variable=name):
                    self.assertTrue(np.all(values[:, column] >= lowest))
                    self.assertTrue(np.all(values[:, column] <= highest))
                    np.testing.assert_array_equal(values[:, column],
                                                  np.round(values[:, column], decimals))


class SeasonPlanTest(unittest.TestCase):
    STEP_MINUTES = 60
    BLOCK_STEPS = timeseries.SEASON_BLOCK_WEEKS * 7 * 24

    def plan(self, blocks=10, seed=6):
        return timeseries.season_plan(blocks * self.BLOCK_STEPS, self.STEP_MINUTES,
                                      np.random.default_rng(seed))

    def test_season_transition_chances_sum_to_one(self):
        for season, chances in timeseries.SEASON_TRANSITIONS.items():
            self.assertEqual(set(chances), set(timeseries.SEASONS))
            self.assertAlmostEqual(sum(chances.values()), 1.0)

    def test_target_season_only_changes_at_block_boundaries(self):
        seasons, _ = self.plan()
        for block_start in range(0, len(seasons), self.BLOCK_STEPS):
            block = seasons[block_start:block_start + self.BLOCK_STEPS]
            self.assertEqual(len(set(block)), 1)

    def test_season_mix_is_a_share_and_glides(self):
        _, mix = self.plan()
        np.testing.assert_allclose(mix.sum(axis=1), 1.0)
        self.assertTrue(np.all(mix >= 0))
        # One hour may move the mix only a little (glide over days, no jump).
        self.assertLess(np.abs(np.diff(mix, axis=0)).max(), 0.05)

    def test_every_room_has_every_season(self):
        # Otherwise a season could leave a Room with no regime to draw.
        for room_id, components in ROOMS.items():
            with self.subTest(room=room_id):
                self.assertEqual({c.season for c in components}, set(timeseries.SEASONS))

    def test_every_room_has_an_empty_regime_in_every_season(self):
        # Otherwise the night rule would leave a Room with no regime to draw.
        for room_id, components in ROOMS.items():
            with self.subTest(room=room_id):
                self.assertEqual({c.season for c in components if not c.occupied},
                                 set(timeseries.SEASONS))


class TimeSeriesTest(unittest.TestCase):
    def test_ar1_keeps_each_regime_distribution(self):
        # Stationary covariance of x_t = B x_prev + N e is B S B^T + N N^T; it must be S.
        for room_id, components in ROOMS.items():
            for c in components:
                with self.subTest(room=room_id, component=c.name):
                    _, pull, noise = timeseries.ar1_matrices(c, 1)
                    sigma = gmm.covariance(c)
                    np.testing.assert_allclose(pull @ sigma @ pull.T + noise @ noise.T,
                                               sigma, rtol=1e-9, atol=1e-9)

    def test_long_run_in_one_regime_matches_its_gaussian(self):
        # An empty regime is allowed day and night, so the run never leaves it.
        warm = replace(SamplingTest.WARM, occupied=False)
        mix = np.tile([0.0, 0.0, 1.0], (100_000, 1))   # summer only
        _, values = timeseries.simulate_room([warm], mix, 1, np.random.default_rng(7))
        for column, name in enumerate(VARIABLES):
            with self.subTest(variable=name):
                self.assertAlmostEqual(values[:, column].mean(), warm.mean[name],
                                       delta=0.3 * warm.std[name])
                self.assertAlmostEqual(values[:, column].std(), warm.std[name],
                                       delta=0.2 * warm.std[name])

    def test_same_seed_gives_same_series(self):
        _, mix = timeseries.season_plan(3000, 1, np.random.default_rng(8))
        first = timeseries.simulate_room(ROOMS["office-1"], mix, 1, np.random.default_rng(9))
        second = timeseries.simulate_room(ROOMS["office-1"], mix, 1, np.random.default_rng(9))
        np.testing.assert_array_equal(first[0], second[0])
        np.testing.assert_array_equal(first[1], second[1])

    def test_night_hours(self):
        self.assertTrue(timeseries.is_night(0, 1))             # 00:00
        self.assertTrue(timeseries.is_night(7 * 60 + 59, 1))   # 07:59
        self.assertFalse(timeseries.is_night(8 * 60, 1))       # 08:00
        self.assertFalse(timeseries.is_night(21 * 60 + 59, 1)) # 21:59
        self.assertTrue(timeseries.is_night(22 * 60, 1))       # 22:00
        self.assertTrue(timeseries.is_night(24 * 60 + 60, 1))  # next day 01:00
        self.assertTrue(timeseries.is_night(5, 60))            # 05:00 with 1 h steps

    def test_rooms_are_empty_at_night(self):
        _, mix = timeseries.season_plan(14 * 24 * 60, 1, np.random.default_rng(13))
        for room_id in ("office-1", "classroom-1"):
            components = ROOMS[room_id]
            regimes, _ = timeseries.simulate_room(components, mix, 1, np.random.default_rng(14))
            occupied = [components[r].occupied for r in regimes]
            with self.subTest(room=room_id):
                self.assertTrue(any(occupied))  # people do come during the day
                for step, is_occupied in enumerate(occupied):
                    if timeseries.is_night(step, 1):
                        self.assertFalse(is_occupied, f"occupied at night, step {step}")

    def test_values_change_smoothly_even_when_regimes_change(self):
        seasons, mix = timeseries.season_plan(20_000, 1, np.random.default_rng(10))
        regimes, values = timeseries.simulate_room(ROOMS["classroom-1"], mix, 1,
                                                   np.random.default_rng(11))
        self.assertGreater(len(set(regimes)), 1)
        t = VARIABLES.index("temperature_c")
        self.assertLess(np.abs(np.diff(values[:, t])).max(), 2.0)


class OutputTest(unittest.TestCase):
    def read_back(self, rows, columns):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "room.csv"
            write_csv(path, rows, columns)
            with path.open() as file:
                return list(csv.DictReader(file))

    def test_sample_rows_and_csv(self):
        rows = sample_rows("classroom-1", ROOMS["classroom-1"], 50, np.random.default_rng(5))
        self.assertEqual(len(rows), 50)
        for row in rows:
            self.assertEqual(list(row), SAMPLE_COLUMNS)
            self.assertTrue(0.0 <= row["comfort_score"] <= 100.0)
        read_back = self.read_back(rows, SAMPLE_COLUMNS)
        self.assertEqual(len(read_back), 50)
        self.assertEqual(list(read_back[0]), SAMPLE_COLUMNS)

    def test_series_rows_and_csv(self):
        rng = np.random.default_rng(12)
        seasons, mix = timeseries.season_plan(100, 1, rng)
        rows = series_rows("office-1", ROOMS["office-1"], seasons, mix, 1, rng)
        self.assertEqual([row["step"] for row in rows], list(range(100)))
        self.assertEqual(rows[1]["simulated_at"], "2026-01-05T00:01:00+03:00")
        for row in rows:
            self.assertEqual(list(row), SERIES_COLUMNS)
        self.assertEqual(list(self.read_back(rows, SERIES_COLUMNS)[0]), SERIES_COLUMNS)


if __name__ == "__main__":
    unittest.main()
