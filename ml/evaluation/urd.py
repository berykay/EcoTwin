"""URD occupancy scores (UR-OC-02, UR-OC-08, UR-OC-09) for any headcount estimator.

Input is one row per Room and minute: week, room_id, simulated_at (or target_at for
forecasts), headcount_true, headcount_pred. Interpretations, where the URD leaves room:

- UR-OC-02: Occupied Minutes are minutes with Ground-Truth Headcount > 0. Passes if, for
  every Room and week, |error| <= 2 in at least 80 % of them.
- UR-OC-08: a class passes if its mean |error| from Class Start + 15 min to Class End is at
  most 20 % of its mean Ground-Truth Headcount. Passes if >= 80 % of classes per week pass.
- UR-OC-09: no accuracy target in the URD; reported as MAE per forecast horizon.

    python -m ml.evaluation.urd predictions.csv timetable.csv      # from the repo root
"""

import argparse
import json

import pandas as pd


def ur_oc_02(df, tolerance=2, share=0.8):
    occ = df[df["headcount_true"] > 0]
    ok = (occ["headcount_pred"] - occ["headcount_true"]).abs() <= tolerance
    per_room = ok.groupby([occ["week"], occ["room_id"]]).mean().rename("share_within_2")
    return {
        "requirement": "UR-OC-02",
        "share_within_2_overall": round(float(ok.mean()), 4),
        "worst_room_week": round(float(per_room.min()), 4),
        "per_room": per_room.groupby(level="room_id").mean().round(4).to_dict(),
        "passed": bool((per_room >= share).all()),
    }


def ur_oc_08(df, timetable, relative=0.2, share=0.8, settle_min=15):
    rows = []
    for _, c in timetable.iterrows():
        start = pd.Timestamp(c["starts_at"]) + pd.Timedelta(minutes=settle_min)
        win = df[(df["room_id"] == c["room_id"]) & (df["simulated_at"] >= start)
                 & (df["simulated_at"] <= pd.Timestamp(c["ends_at"]))]
        for week, w in win.groupby("week"):
            mae = (w["headcount_pred"] - w["headcount_true"]).abs().mean()
            truth = w["headcount_true"].mean()
            rows.append({"week": week, "passed": bool(mae <= relative * truth),
                         "rel_error": float(mae / truth) if truth else 0.0})
    classes = pd.DataFrame(rows)
    per_week = classes.groupby("week")["passed"].mean()
    return {
        "requirement": "UR-OC-08",
        "classes": len(classes),
        "share_classes_passed": round(float(classes["passed"].mean()), 4),
        "mean_rel_error": round(float(classes["rel_error"].mean()), 4),
        "passed": bool((per_week >= share).all()),
    }


def ur_oc_09(forecast):
    err = (forecast["headcount_pred"] - forecast["headcount_true"]).abs()
    occ = forecast["headcount_true"] > 0
    return {
        "requirement": "UR-OC-09",
        "mae_by_horizon": err.groupby(forecast["horizon"]).mean().round(3).to_dict(),
        "mae_occupied_by_horizon": err[occ].groupby(forecast["horizon"][occ]).mean().round(3).to_dict(),
    }


def report(nowcast, timetable, forecast=None):
    out = {"UR-OC-02": ur_oc_02(nowcast), "UR-OC-08": ur_oc_08(nowcast, timetable)}
    if forecast is not None:
        out["UR-OC-09"] = ur_oc_09(forecast)
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("predictions", help="CSV: week, room_id, simulated_at, headcount_true, headcount_pred")
    parser.add_argument("timetable", help="CSV: room_id, starts_at, ends_at, enrolment")
    args = parser.parse_args()
    pred = pd.read_csv(args.predictions, parse_dates=["simulated_at"])
    tt = pd.read_csv(args.timetable, comment="#")
    print(json.dumps(report(pred, tt), indent=2))


if __name__ == "__main__":
    main()
