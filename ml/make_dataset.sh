#!/usr/bin/env bash
# Generates N noisy, labelled weeks for training: data/generated/measured/ml-s<seed>.csv
#   bash ml/make_dataset.sh            # 24 weeks, seeds 1..24
#   bash ml/make_dataset.sh 4          # 4 weeks
# Every week uses the mock-w46 timetable and weather with a different occupancy seed.
# Odd seeds run the devices by the Baseline schedule (tools.run_baseline), even seeds by
# EcoTwin's rules replayed in the simulator (tools.run_rules), so the model sees the CO2 and
# temperature dynamics of both: live, the ventilation switches at 900/700 ppm, not by the clock.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
weeks="${1:-24}"
scen_dir="$root/data/generated/ml-scenarios"   # fixtures + true logs, git-ignored
for seed in $(seq 1 "$weeks"); do
  id="ml-s$seed"
  if (( seed % 2 == 0 )); then runner=tools.run_rules; else runner=tools.run_baseline; fi
  (cd "$root/simulator" &&
    python -m tools.make_mock_scenario --scenario-id "$id" --seed "$seed" --data-dir "$scen_dir" >/dev/null &&
    python -m "$runner" --scenario "$id" --run-id "$id" --data-dir "$scen_dir" >/dev/null)
  (cd "$root/data/generation" &&
    python add_noise.py "$scen_dir/generated/evaluation-logs/$id.csv" --seed "$seed" \
      --out "$root/data/generated/measured/$id.csv")
  cp "$scen_dir/fixtures/$id/timetable.csv" "$root/data/generated/measured/$id.timetable.csv"
  cp "$scen_dir/fixtures/$id/occupancy.csv" "$root/data/generated/measured/$id.events.csv"
  cp "$scen_dir/fixtures/$id/config.yaml" "$root/data/generated/measured/$id.config.yaml"
done
