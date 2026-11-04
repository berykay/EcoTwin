#!/usr/bin/env bash
# Generates N noisy, labelled weeks for training: data/generated/measured/ml-s<seed>.csv
#   bash ml/make_dataset.sh            # 12 weeks, seeds 1..12
#   bash ml/make_dataset.sh 4          # 4 weeks
# Every week uses the mock-w46 timetable and weather with a different occupancy seed.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
weeks="${1:-12}"
scen_dir="$root/data/generated/ml-scenarios"   # fixtures + true logs, git-ignored
for seed in $(seq 1 "$weeks"); do
  id="ml-s$seed"
  (cd "$root/simulator" &&
    python -m tools.make_mock_scenario --scenario-id "$id" --seed "$seed" --data-dir "$scen_dir" >/dev/null &&
    python -m tools.run_baseline --scenario "$id" --run-id "$id" --data-dir "$scen_dir" >/dev/null)
  (cd "$root/data/generation" &&
    python add_noise.py "$scen_dir/generated/evaluation-logs/$id.csv" --seed "$seed" \
      --out "$root/data/generated/measured/$id.csv")
  cp "$scen_dir/fixtures/$id/timetable.csv" "$root/data/generated/measured/$id.timetable.csv"
  cp "$scen_dir/fixtures/$id/occupancy.csv" "$root/data/generated/measured/$id.events.csv"
  cp "$scen_dir/fixtures/$id/config.yaml" "$root/data/generated/measured/$id.config.yaml"
done
