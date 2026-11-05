"""Run a Baseline Run offline and write its Evaluation Log (contract sections 7-8).

    python -m tools.run_baseline                                   # from simulator/
    python -m tools.run_baseline --scenario mock-w46 --run-id base-w46

No MQTT: EcoTwin is not connected in a Baseline Run, so the run only needs the
Scenario files. The devices follow the Manual Behaviour Model and the run is
fully deterministic.
"""

import argparse
import sys
from pathlib import Path

from generators.evaluation_log import EvaluationLog, log_path
from models import floor
from models.baseline import manual_device_states
from scenarios.loader import DEFAULT_DATA_DIR, ScenarioError, load_scenario


def run_baseline(scenario, run_id, path, steps=None):
    """Run the Manual Behaviour Model over the Scenario and write the log to `path`."""
    def device_states(room_id, params, step_start):
        return manual_device_states(step_start, params.has_ventilation)

    with EvaluationLog(path, run_id, scenario, run_type="baseline") as log:
        for step, simulated_at, results in floor.run_steps(scenario, device_states, steps):
            for room_id, result in results.items():
                log.write(step, simulated_at, room_id, result)
    return log.rows


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--scenario", default="mock-w46")
    parser.add_argument("--run-id", default="base-w46")
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    args = parser.parse_args()

    try:
        scenario = load_scenario(args.scenario, args.data_dir)
    except ScenarioError as exc:
        print(f"scenario error: {exc}", file=sys.stderr)
        return 2
    path = log_path(args.data_dir, args.run_id)
    rows = run_baseline(scenario, args.run_id, path)
    print(f"{path}: {rows} rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
