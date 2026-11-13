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


if __name__ == "__main__":
    unittest.main()
