"""Live occupancy predictor: the only module the backend needs to import.

    from ml.predictor import OccupancyPredictor
    predictor = OccupancyPredictor()                   # loads ml/artifacts/occupancy-xgb.json
    rows = predictor.predict(readings, timetable, card_reads, office_assignment)

`readings` must hold at least the last 30 min of every Room (input columns are in
ml/preprocessing/features.py). Each returned row is JSON-ready and maps to the
`occupancy_estimates` table plus a forecast:

    {"room_id": "classroom-1", "simulated_at": "2026-11-09T10:00:00+03:00",
     "headcount": 29, "occupancy_state": "occupied", "forecast": [29, 29, ..., 30],
     "co2_headcount": 27, "low_confidence": False, "capacity_exceeded": False}

forecast[i] is the predicted Headcount i + 1 minutes ahead (UR-OC-09, 60 values);
it is None when the call was made with ``forecast=False`` (a nowcast every minute
is cheaper than the 60 horizons, which UR-OC-09 needs only every 5 min).

co2_headcount is the CO2 mass-balance Headcount of a Classroom In Session
(UR-OC-07, ml/mass_balance.py), None for other Rooms and outside classes. It is
held beside the model's Headcount, not in its place: on the labelled test weeks
the model is within 2 persons in 82-98 % of class minutes and the mass balance
in 55-70 %, so replacing one with the other would fail UR-OC-02.

low_confidence (SDD 2.4) is set when the CO2 reading of the Room is stale or
rejected (``stale_co2``) or its window is open; capacity_exceeded when the mass
balance had to be clipped to the Room capacity (use case V, 4B).

Scenario values (UR-OC-10): ``attendance_rate`` (IF-07) and ``capacity``
({room_id: persons}, the rooms table) replace the constants of features.py.
"""

from pathlib import Path

import numpy as np
import pandas as pd

from ml.mass_balance import co2_headcount
from ml.preprocessing.features import (ATTENDANCE_RATE, CAPACITY, FEATURES, expected_headcount,
                                       room_kind, sensor_features, target_features)

ARTIFACT_DIR = Path(__file__).resolve().parent / "artifacts"
FORECAST_MIN = 60
UNOCCUPIED_AFTER_MIN = 15                  # UR-OC-03: 15 min at 0 -> Unoccupied


def room_capacity(room_id, capacity=None):
    """Capacity of a Room: the Scenario's value when given, else the floor default by kind."""
    if capacity and room_id in capacity:
        return int(capacity[room_id])
    return CAPACITY[room_kind(room_id)]


def postprocess(pred, room_ids, capacity=None):
    """Round to whole persons and clip to the Room capacity."""
    cap = pd.Series(room_ids).map(lambda r: room_capacity(r, capacity)).to_numpy()
    return np.clip(np.rint(pred), 0, cap).astype(int)


def apply_expected_headcount(forecast, now, room_id, timetable, attendance_rate=ATTENDANCE_RATE, capacity=None):
    """UR-OC-10: within 30 min before a class, predict its Expected Headcount for the class
    (never more than the Room holds)."""
    tt = timetable[timetable["room_id"] == room_id]
    times = now + pd.to_timedelta(np.arange(1, len(forecast) + 1), unit="min")
    cap = room_capacity(room_id, capacity)
    for _, c in tt.iterrows():
        start, end = pd.Timestamp(c["starts_at"]), pd.Timestamp(c["ends_at"])
        if start - pd.Timedelta(minutes=30) <= now < start:
            inside = (times >= start) & (times <= end)
            forecast[inside] = min(cap, int(expected_headcount(c["enrolment"], attendance_rate)))
    return forecast


def in_session(timetable, room_id, now):
    tt = timetable[timetable["room_id"] == room_id]
    return bool(((tt["starts_at"] <= now) & (now < tt["ends_at"])).any())


class OccupancyPredictor:
    def __init__(self, model_path=ARTIFACT_DIR / "occupancy-xgb.json"):
        import xgboost as xgb
        self.booster = xgb.Booster()
        self.booster.load_model(str(model_path))

    def _predict(self, feats, capacity=None):
        import xgboost as xgb
        pred = self.booster.predict(xgb.DMatrix(feats[FEATURES], feature_names=FEATURES))
        return postprocess(pred, feats["room_id"], capacity)

    def predict(self, readings, timetable, card_reads, office_assignment, horizon=FORECAST_MIN,
                attendance_rate=ATTENDANCE_RATE, capacity=None, forecast=True, stale_co2=(),
                volumes=None):
        base = sensor_features(readings)
        now = base.groupby("room_id")["simulated_at"].transform("max")
        recent = base[base["simulated_at"] > now - pd.Timedelta(minutes=UNOCCUPIED_AFTER_MIN)]
        latest = base[base["simulated_at"] == now]

        # Nowcast for the last 15 min (Occupancy State) and, when asked, every horizon for the
        # latest minute, in one feature pass.
        horizons = range(1, horizon + 1) if forecast else ()
        rows = pd.concat([recent.assign(h=0)] + [latest.assign(h=h) for h in horizons], ignore_index=True)
        feats = target_features(rows.drop(columns="h"), rows["h"].to_numpy(), timetable,
                                card_reads, office_assignment, attendance_rate)
        feats["headcount"] = self._predict(feats, capacity)
        nowcast, future = feats[feats["horizon"] == 0], feats[feats["horizon"] > 0]

        timetable = timetable.assign(starts_at=pd.to_datetime(timetable["starts_at"]),
                                     ends_at=pd.to_datetime(timetable["ends_at"]))
        stale = set(stale_co2)
        out = []
        for room_id, hist in nowcast.groupby("room_id"):
            hist = hist.sort_values("simulated_at")
            t = hist["simulated_at"].iloc[-1]
            window_open = bool(hist["window_open"].iloc[-1])
            cap = room_capacity(room_id, capacity)
            row = {
                "room_id": room_id,
                "simulated_at": t.isoformat(),
                "headcount": int(hist["headcount"].iloc[-1]),
                # UR-OC-03/04: Occupied as soon as > 0, Unoccupied after 15 min at 0.
                "occupancy_state": "occupied" if hist["headcount"].gt(0).any() else "unoccupied",
                "forecast": None,
                "co2_headcount": None,
                "low_confidence": room_id in stale or window_open,
                "capacity_exceeded": False,
            }
            if forecast:
                fc = future[future["room_id"] == room_id].sort_values("horizon")["headcount"].to_numpy(copy=True)
                row["forecast"] = apply_expected_headcount(fc, t, room_id, timetable, attendance_rate, capacity).tolist()
            if room_kind(room_id) == "classroom" and room_id not in stale and in_session(timetable, room_id, t):
                room_hist = base.loc[base["room_id"] == room_id].sort_values("simulated_at")
                mb = co2_headcount(room_hist["co2_ppm"].to_list(), room_hist["vent_on"].astype(bool).to_list(),
                                   window_open, cap,
                                   **({"volume_m3": volumes[room_id]} if volumes and room_id in volumes else {}))
                if mb is not None:
                    row["co2_headcount"] = mb.headcount
                    row["low_confidence"] = row["low_confidence"] or mb.low_confidence
                    row["capacity_exceeded"] = mb.capacity_exceeded
            out.append(row)
        return out
