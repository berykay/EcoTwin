"""Train the occupancy model (nowcast + 60 min forecast) and write its URD report.

    bash ml/make_dataset.sh 24            # labelled weeks -> data/generated/measured/
    python -m ml.training.train           # from the repo root (full: 1500 trees, ~15-30 min on CPU)
    python -m ml.training.train --fast    # 300 trees, half the rows: a few minutes on CPU
    python -m ml.training.train --device cuda   # NVIDIA GPU (CUDA build of xgboost)

One XGBoost regressor covers every horizon: `horizon` is a feature, horizon 0 is
the current Headcount (UR-OC-01/02/07/08) and 1-60 the forecast (UR-OC-09).
Weeks are split, never minutes: 1-8 train, 9-10 early stopping, 11-12 test.
Writes ml/artifacts/occupancy-xgb.json, occupancy-meta.json and urd-report.json.
"""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
import xgboost as xgb
import yaml

from ml.evaluation import urd
from ml.predictor import ARTIFACT_DIR, postprocess
from ml.preprocessing.features import FEATURES, QUANTITIES, sensor_features, target_features

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "generated" / "measured"
TRAIN_HORIZONS = [0, 1, 5, 10, 15, 20, 30, 40, 50, 60]
TEST_HORIZONS = [1, 5, 15, 30, 45, 60]
FORECAST_SAMPLE = 0.15                   # share of rows kept for each horizon > 0
PARAMS = dict(n_estimators=1500, learning_rate=0.05, max_depth=8, subsample=0.8,
              colsample_bytree=0.8, min_child_weight=5, tree_method="hist",
              early_stopping_rounds=50, n_jobs=-1)
FAST_PARAMS = dict(n_estimators=300, learning_rate=0.15, max_depth=6, early_stopping_rounds=20)
FAST_TRAIN_SAMPLE = 0.5                  # share of training rows kept with --fast


def load_week(prefix):
    """Evaluation Log with sensor noise -> (readings, truth, timetable, card reads, assignment)."""
    log = pd.read_csv(f"{prefix}.csv", comment="#", parse_dates=["simulated_at"])
    readings = pd.DataFrame({
        "room_id": log["room_id"], "simulated_at": log["simulated_at"],
        **{q: log[f"measured_{q}"] for q in QUANTITIES},
        "window_open": log["window_state"] == "open", "ac_on": log["ac_state"] == "on",
        "vent_on": log["vent_state"] == "on", "purifier_on": log["purifier_state"] == "on",
    })
    truth = log[["room_id", "simulated_at", "ground_truth_headcount"]].rename(
        columns={"simulated_at": "target_at", "ground_truth_headcount": "headcount_true"})
    timetable = pd.read_csv(f"{prefix}.timetable.csv", comment="#").rename(
        columns={"classroom": "room_id", "class_start": "starts_at", "class_end": "ends_at"})
    events = pd.read_csv(f"{prefix}.events.csv", comment="#")
    cards = events[events["event"] == "card_read"].rename(columns={"time": "simulated_at"})
    config = yaml.safe_load(Path(f"{prefix}.config.yaml").read_text(encoding="utf-8"))
    return readings, truth, timetable, cards[["simulated_at", "role", "pseudonym"]], config["office_assignment"]


def week_rows(prefix, horizons, sample, seed):
    """Feature rows with labels for one week and the given horizons."""
    readings, truth, timetable, cards, assignment = load_week(prefix)
    base = sensor_features(readings)
    rng = np.random.default_rng(seed)
    parts = []
    for h in horizons:
        rows = base if (h == 0 or sample >= 1) else base[rng.random(len(base)) < sample]
        feats = target_features(rows, h, timetable, cards, assignment)
        parts.append(feats.merge(truth, on=["room_id", "target_at"], how="inner"))
    out = pd.concat(parts, ignore_index=True)
    out["week"] = Path(prefix).name
    return out, timetable


def dataset(weeks, horizons, sample):
    frames = [week_rows(DATA_DIR / w, horizons, sample, seed=i)[0] for i, w in enumerate(weeks)]
    return pd.concat(frames, ignore_index=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--weeks", type=int, default=24, help="weeks ml-s1..N; last 2 test, 2 before validation")
    parser.add_argument("--fast", action="store_true",
                        help="quick model: fewer, shallower trees on half the rows (slightly less accurate)")
    parser.add_argument("--device", default="cpu", help="xgboost device: cpu or cuda (NVIDIA GPU)")
    parser.add_argument("--sample", type=float, default=None,
                        help="share of training rows to keep, 0-1 (default 1, or 0.5 with --fast)")
    args = parser.parse_args()
    params = dict(PARAMS, device=args.device)
    if args.fast:
        params.update(FAST_PARAMS)
    sample = args.sample if args.sample is not None else (FAST_TRAIN_SAMPLE if args.fast else 1.0)
    weeks = [f"ml-s{i}" for i in range(1, args.weeks + 1)]
    train_w, val_w, test_w = weeks[:-4], weeks[-4:-2], weeks[-2:]

    train = dataset(train_w, TRAIN_HORIZONS, FORECAST_SAMPLE)
    val = dataset(val_w, TRAIN_HORIZONS, FORECAST_SAMPLE)
    if sample < 1:
        train = train.sample(frac=sample, random_state=0)
    print(f"train {len(train):,} rows ({train_w[0]}..{train_w[-1]}), validation {len(val):,} rows, "
          f"{params['n_estimators']} trees max, device {args.device}")

    # The native API, not XGBRegressor: the scikit-learn wrapper would pull in scikit-learn for
    # nothing else (SDD Table 13 lists numpy, pandas and XGBoost only).
    booster_params = {k: v for k, v in params.items()
                      if k not in ("n_estimators", "early_stopping_rounds", "n_jobs")}
    booster_params["nthread"] = params.get("n_jobs", -1)
    dtrain = xgb.DMatrix(train[FEATURES], label=train["headcount_true"], feature_names=FEATURES)
    dval = xgb.DMatrix(val[FEATURES], label=val["headcount_true"], feature_names=FEATURES)
    model = xgb.train(booster_params, dtrain, num_boost_round=params["n_estimators"],
                      evals=[(dval, "validation")], early_stopping_rounds=params["early_stopping_rounds"],
                      verbose_eval=200)
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    model.save_model(ARTIFACT_DIR / "occupancy-xgb.json")

    # Test: every minute for the nowcast, a few horizons for the forecast.
    now, fc, timetable = [], [], None
    for w in test_w:
        rows, timetable = week_rows(DATA_DIR / w, [0] + TEST_HORIZONS, 1.0, seed=0)
        rows["headcount_pred"] = postprocess(model.predict(xgb.DMatrix(rows[FEATURES], feature_names=FEATURES)),
                                             rows["room_id"])
        now.append(rows[rows["horizon"] == 0])
        fc.append(rows[rows["horizon"] > 0])
    now, fc = pd.concat(now), pd.concat(fc)
    baseline = now.assign(headcount_pred=now["expected_headcount"])   # timetable only, for comparison
    report = {
        "model": urd.report(now, timetable, fc),
        "timetable_only_baseline": urd.report(baseline, timetable),
    }
    meta = {"features": FEATURES, "best_iteration": int(model.best_iteration),
            "params": {k: v for k, v in params.items() if k != "n_jobs"}, "train_sample": sample,
            "train_weeks": train_w, "validation_weeks": val_w, "test_weeks": test_w}
    (ARTIFACT_DIR / "occupancy-meta.json").write_text(json.dumps(meta, indent=2))
    (ARTIFACT_DIR / "urd-report.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
