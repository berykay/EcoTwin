"""Live occupancy predictor: the only module the backend needs to import.

    from ml.predictor import OccupancyPredictor
    predictor = OccupancyPredictor()                   # loads ml/artifacts/occupancy-xgb.json
    rows = predictor.predict(readings, timetable, card_reads, office_assignment)

`readings` must hold at least the last 30 min of every Room (input columns are in
ml/preprocessing/features.py). Each returned row is JSON-ready and maps to the
`occupancy_estimates` table plus a forecast:

    {"room_id": "classroom-1", "simulated_at": "2026-11-09T10:00:00+03:00",
     "headcount": 29, "occupancy_state": "occupied", "forecast": [29, 29, ..., 30]}

forecast[i] is the predicted Headcount i + 1 minutes ahead (UR-OC-09, 60 values).
"""

from pathlib import Path

import numpy as np
import pandas as pd

from ml.preprocessing.features import (CAPACITY, FEATURES, expected_headcount, room_kind,
                                       sensor_features, target_features)

ARTIFACT_DIR = Path(__file__).resolve().parent / "artifacts"
FORECAST_MIN = 60
UNOCCUPIED_AFTER_MIN = 15                  # UR-OC-03: 15 min at 0 -> Unoccupied


def postprocess(pred, room_ids, capacity=CAPACITY):
    """Round to whole persons and clip to the Room capacity."""
    cap = pd.Series(room_ids).map(lambda r: capacity[room_kind(r)]).to_numpy()
    return np.clip(np.rint(pred), 0, cap).astype(int)


def apply_expected_headcount(forecast, now, room_id, timetable):
    """UR-OC-10: within 30 min before a class, predict its Expected Headcount for the class."""
    tt = timetable[timetable["room_id"] == room_id]
    times = now + pd.to_timedelta(np.arange(1, len(forecast) + 1), unit="min")
    for _, c in tt.iterrows():
        start, end = pd.Timestamp(c["starts_at"]), pd.Timestamp(c["ends_at"])
        if start - pd.Timedelta(minutes=30) <= now < start:
            inside = (times >= start) & (times <= end)
            forecast[inside] = int(expected_headcount(c["enrolment"]))
    return forecast


class OccupancyPredictor:
    def __init__(self, model_path=ARTIFACT_DIR / "occupancy-xgb.json"):
        import xgboost as xgb
        self.booster = xgb.Booster()
        self.booster.load_model(str(model_path))

    def _predict(self, feats):
        import xgboost as xgb
        pred = self.booster.predict(xgb.DMatrix(feats[FEATURES], feature_names=FEATURES))
        return postprocess(pred, feats["room_id"])

    def predict(self, readings, timetable, card_reads, office_assignment, horizon=FORECAST_MIN):
        base = sensor_features(readings)
        now = base.groupby("room_id")["simulated_at"].transform("max")
        recent = base[base["simulated_at"] > now - pd.Timedelta(minutes=UNOCCUPIED_AFTER_MIN)]
        latest = base[base["simulated_at"] == now]

        # Nowcast for the last 15 min (Occupancy State) and every horizon for the latest minute,
        # in one feature pass.
        rows = pd.concat([recent.assign(h=0)] + [latest.assign(h=h) for h in range(1, horizon + 1)],
                         ignore_index=True)
        feats = target_features(rows.drop(columns="h"), rows["h"].to_numpy(), timetable,
                                card_reads, office_assignment)
        feats["headcount"] = self._predict(feats)
        nowcast, future = feats[feats["horizon"] == 0], feats[feats["horizon"] > 0]

        timetable = timetable.assign(starts_at=pd.to_datetime(timetable["starts_at"]),
                                     ends_at=pd.to_datetime(timetable["ends_at"]))
        out = []
        for room_id, hist in nowcast.groupby("room_id"):
            hist = hist.sort_values("simulated_at")
            t = hist["simulated_at"].iloc[-1]
            forecast = future[future["room_id"] == room_id].sort_values("horizon")["headcount"].to_numpy(copy=True)
            out.append({
                "room_id": room_id,
                "simulated_at": t.isoformat(),
                "headcount": int(hist["headcount"].iloc[-1]),
                # UR-OC-03/04: Occupied as soon as > 0, Unoccupied after 15 min at 0.
                "occupancy_state": "occupied" if hist["headcount"].gt(0).any() else "unoccupied",
                "forecast": apply_expected_headcount(forecast, t, room_id, timetable).tolist(),
            })
        return out
