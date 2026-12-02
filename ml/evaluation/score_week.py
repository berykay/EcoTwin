"""Score a model on one labelled week that was not in its training (UR-OC-02, UR-OC-08).

    python -m ml.evaluation.score_week data/generated/measured/w46-rules            # from the repo root
    python -m ml.evaluation.score_week data/generated/measured/w46-rules --model ml/artifacts/occupancy-xgb.json

The week is a prefix like the training weeks (<prefix>.csv with measured_* columns,
<prefix>.timetable.csv, <prefix>.events.csv, <prefix>.config.yaml). The closest
stand-in for a live week without a database is mock-w46 run under the rules
(docs in ml/README.md, "Değerlendirme").
"""

import argparse
import json

import pandas as pd
import xgboost as xgb

from ml.evaluation import urd
from ml.predictor import ARTIFACT_DIR, postprocess
from ml.preprocessing.features import FEATURES, build_features
from ml.training.train import load_week


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("prefix", help="week files without extension, e.g. data/generated/measured/w46-rules")
    parser.add_argument("--model", default=str(ARTIFACT_DIR / "occupancy-xgb.json"))
    args = parser.parse_args()

    readings, truth, timetable, cards, assignment = load_week(args.prefix)
    rows = build_features(readings, timetable, cards, assignment, horizon=0)
    booster = xgb.Booster()
    booster.load_model(args.model)
    rows["headcount_pred"] = postprocess(booster.predict(xgb.DMatrix(rows[FEATURES], feature_names=FEATURES)),
                                         rows["room_id"])
    rows = rows.merge(truth.rename(columns={"target_at": "simulated_at"}), on=["room_id", "simulated_at"])
    rows["week"] = args.prefix.rsplit("/", 1)[-1]
    report = {"UR-OC-02": urd.ur_oc_02(rows), "UR-OC-08": urd.ur_oc_08(rows, timetable)}
    print(json.dumps(report, indent=2))
    classrooms = {k: v for k, v in report["UR-OC-02"]["per_room"].items() if k.startswith("classroom")}
    print(f"\nclassrooms within 2 persons: {classrooms}; classes passed: "
          f"{report['UR-OC-08']['share_classes_passed']:.0%}; mean relative error "
          f"{report['UR-OC-08']['mean_rel_error']:.1%}")


if __name__ == "__main__":
    main()
