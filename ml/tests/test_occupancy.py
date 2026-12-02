"""python -m unittest discover -s ml/tests -t .      (from the repo root)"""

import unittest

import numpy as np
import pandas as pd

from ml.evaluation import urd
from ml.preprocessing.features import FEATURES, build_features

T0 = pd.Timestamp("2026-11-09T09:00:00+03:00")
TIMETABLE = pd.DataFrame({"room_id": ["classroom-1"], "starts_at": [T0 + pd.Timedelta(minutes=40)],
                          "ends_at": [T0 + pd.Timedelta(minutes=150)], "enrolment": [30]})
CARDS = pd.DataFrame({"simulated_at": [T0 + pd.Timedelta(minutes=20)] * 3 + [T0 + pd.Timedelta(minutes=5)],
                      "role": ["student"] * 3 + ["professor"], "pseudonym": ["s1", "s2", "s3", "p1"]})


def readings(minutes=40, rooms=("classroom-1", "office-1")):
    rows = []
    for room in rooms:
        for m in range(minutes):
            rows.append({"room_id": room, "simulated_at": T0 + pd.Timedelta(minutes=m),
                         "temperature_c": 21.0, "relative_humidity_pct": 40.0, "co2_ppm": 420.0 + 5 * m,
                         "pm25_ugm3": 8.0, "window_open": False, "ac_on": True, "vent_on": False,
                         "purifier_on": False})
    return pd.DataFrame(rows)


class FeatureTests(unittest.TestCase):
    def test_no_ground_truth_in_features(self):
        self.assertFalse(any("true" in f or "ground" in f for f in FEATURES))

    def test_timetable_and_card_reads(self):
        f = build_features(readings(), TIMETABLE, CARDS, {"p1": "office-1"}, horizon=30)
        last = f[f["room_id"] == "classroom-1"].iloc[-1]          # t = 09:39, target 10:09
        self.assertEqual(last["in_session"], 1.0)
        self.assertEqual(last["expected_headcount"], 24.0)        # round(30 x 0.8)
        self.assertEqual(last["student_reads"], 3.0)
        office = f[f["room_id"] == "office-1"].iloc[-1]
        self.assertEqual(office["prof_reads_today"], 1.0)
        self.assertEqual(office["in_session"], 0.0)
        self.assertFalse(f[FEATURES].isna().any().any())


class UrdTests(unittest.TestCase):
    def frame(self, error):
        t = pd.date_range(T0, periods=200, freq="1min")
        truth = np.where((t >= TIMETABLE.starts_at[0]) & (t <= TIMETABLE.ends_at[0]), 20, 0)
        return pd.DataFrame({"week": "w", "room_id": "classroom-1", "simulated_at": t,
                             "headcount_true": truth, "headcount_pred": truth + error * (truth > 0)})

    def test_pass_and_fail(self):
        good, bad = self.frame(2), self.frame(5)
        self.assertTrue(urd.ur_oc_02(good)["passed"])
        self.assertFalse(urd.ur_oc_02(bad)["passed"])
        self.assertTrue(urd.ur_oc_08(good, TIMETABLE)["passed"])   # 2/20 = 10 %
        self.assertFalse(urd.ur_oc_08(bad, TIMETABLE)["passed"])   # 5/20 = 25 %


class MassBalanceTests(unittest.TestCase):
    """UR-OC-07: N = [V dC/dt + Q (C - C_out)] / G with the floor model's constants."""

    def test_steady_state_with_ventilation(self):
        from ml.mass_balance import co2_headcount
        # 20 persons at equilibrium with the ventilation unit On: C - C_out = N G / Q
        q = 0.4 * 210 / 3600 + 1200 / 3600
        c = 420 + 20 * 5.2e-6 / q * 1e6
        out = co2_headcount([c] * 15, vent_on=True, window_open=False, capacity=40)
        self.assertEqual(out.headcount, 20)
        self.assertFalse(out.low_confidence or out.capacity_exceeded)

    def test_rising_co2_without_ventilation_counts_the_slope(self):
        from ml.mass_balance import co2_headcount
        # dC/dt of 10 ppm/min in 210 m3 is 3.5e-5 m3/s of CO2: about 7 persons plus the leak term
        c = [600 + 10 * i for i in range(15)]
        out = co2_headcount(c, vent_on=False, window_open=False, capacity=40)
        leak = 0.4 * 210 / 3600 * (np.mean(c) - 420) * 1e-6 / 5.2e-6
        self.assertEqual(out.headcount, int(round(210 * 10 / 60 * 1e-6 / 5.2e-6 + leak)))

    def test_window_open_capacity_and_missing_samples(self):
        from ml.mass_balance import co2_headcount
        c = [420 + 40 * i for i in range(15)]
        out = co2_headcount(c, vent_on=True, window_open=False, capacity=10)
        self.assertTrue(out.capacity_exceeded and out.headcount == 10)   # 4B: clipped and reported
        full = co2_headcount(c, vent_on=True, window_open=False, capacity=int(out.raw / 1.1))
        self.assertTrue(full.headcount == int(out.raw / 1.1) and not full.capacity_exceeded)   # within the method's error
        out = co2_headcount(c, vent_on=True, window_open=True, capacity=10)
        self.assertTrue(out.low_confidence and out.headcount == 10)      # 3B: flow unknown ...
        self.assertFalse(out.capacity_exceeded)                          # ... so no anomaly on it
        self.assertIsNone(co2_headcount(c[:14], False, False, 40))       # too short
        mixed = co2_headcount(c, [False] * 10 + [True] * 5, False, capacity=10)
        self.assertTrue(mixed.low_confidence and not mixed.capacity_exceeded)   # Q changed inside the window
        self.assertIsNone(co2_headcount(c[:-1] + [float("nan")], False, False, 40))   # a rejected sample


class PredictorTests(unittest.TestCase):
    def test_output_rows(self):
        import tempfile, xgboost as xgb
        from ml.predictor import OccupancyPredictor
        rng = np.random.default_rng(0)
        model = xgb.train({"max_depth": 2}, xgb.DMatrix(rng.random((50, len(FEATURES))),
                          label=rng.random(50) * 10, feature_names=FEATURES), num_boost_round=3)
        with tempfile.TemporaryDirectory() as tmp:
            model.save_model(f"{tmp}/m.json")
            out = OccupancyPredictor(f"{tmp}/m.json").predict(readings(), TIMETABLE, CARDS, {"p1": "office-1"})
        self.assertEqual({r["room_id"] for r in out}, {"classroom-1", "office-1"})
        for r in out:
            self.assertEqual(len(r["forecast"]), 60)
            self.assertIn(r["occupancy_state"], ("occupied", "unoccupied"))
            self.assertLessEqual(max(r["forecast"]), 40)
        classroom = next(r for r in out if r["room_id"] == "classroom-1")
        self.assertEqual(classroom["forecast"][5], 24)             # UR-OC-10 at class start
        self.assertIsNone(classroom["co2_headcount"])             # not In Session yet at 09:39
        self.assertFalse(classroom["low_confidence"])

    def test_scenario_values_nowcast_only_and_flags(self):
        import tempfile, xgboost as xgb
        from ml.predictor import OccupancyPredictor
        rng = np.random.default_rng(0)
        model = xgb.train({"max_depth": 2}, xgb.DMatrix(rng.random((50, len(FEATURES))),
                          label=rng.random(50) * 10, feature_names=FEATURES), num_boost_round=3)
        with tempfile.TemporaryDirectory() as tmp:
            model.save_model(f"{tmp}/m.json")
            p = OccupancyPredictor(f"{tmp}/m.json")
            # UR-OC-10 with the Scenario's Attendance Rate and capacity instead of the constants
            out = p.predict(readings(), TIMETABLE, CARDS, {"p1": "office-1"}, attendance_rate=0.5,
                            capacity={"classroom-1": 12})
            classroom = next(r for r in out if r["room_id"] == "classroom-1")
            self.assertEqual(classroom["forecast"][5], 12)         # round(30 x 0.5) = 15, clipped to 12
            self.assertLessEqual(classroom["headcount"], 12)
            # In Session: the CO2 mass balance is held beside the model's Headcount (UR-OC-07)
            out = p.predict(readings(minutes=60), TIMETABLE, CARDS, {"p1": "office-1"}, forecast=False,
                            stale_co2={"office-1"})
            classroom = next(r for r in out if r["room_id"] == "classroom-1")
            office = next(r for r in out if r["room_id"] == "office-1")
            self.assertIsNone(classroom["forecast"])
            self.assertIsNotNone(classroom["co2_headcount"])
            self.assertTrue(office["low_confidence"] and office["co2_headcount"] is None)


if __name__ == "__main__":
    unittest.main()
