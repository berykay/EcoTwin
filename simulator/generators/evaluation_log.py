"""Evaluation Log writer (IF-12, contract section 8): true Room values, energy per
Actuator and the Ground-Truth Headcount per step (UR-SM-09, UR-SM-10).

Numbers have a fixed number of decimals and nothing depends on the wall clock
or the machine, so two runs of the same Scenario give the same file except for
the run_id line (TS-03).
"""

import csv
from pathlib import Path

SCHEMA_VERSION = 1
COLUMNS = [
    "step", "simulated_at", "room_id",
    "temperature_c", "relative_humidity_pct", "co2_ppm", "pm25_ugm3",
    "window_state", "ground_truth_headcount",
    "ac_state", "ac_setpoint_c", "ac_energy_wh",
    "vent_state", "vent_energy_wh",
    "purifier_state", "purifier_energy_wh",
]


def log_path(data_dir, run_id):
    return Path(data_dir) / "generated" / "evaluation-logs" / f"{run_id}.csv"


def _state(on):
    return "on" if on else "standby"


class EvaluationLog:
    """Write with `with EvaluationLog(...) as log: log.write(...)`."""

    def __init__(self, path, run_id, scenario, run_type):
        self.path = Path(path)
        self.header = [
            f"# schema_version: {SCHEMA_VERSION}",
            f"# run_id: {run_id}",
            f"# scenario_id: {scenario.scenario_id}",
            f"# seed: {scenario.seed}",
            f"# run_type: {run_type}",
        ]
        self.rows = 0

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.file = self.path.open("w", encoding="utf-8", newline="")
        for line in self.header:
            self.file.write(line + "\n")
        self.writer = csv.writer(self.file, lineterminator="\n")
        self.writer.writerow(COLUMNS)
        return self

    def __exit__(self, *exc_info):
        self.file.close()

    def write(self, step, simulated_at, room_id, result):
        """One row for one Room and step; result is a floor.StepResult."""
        state, devices, energy = result.state, result.devices, result.energy_wh
        has_vent = energy["vent"] is not None
        self.writer.writerow([
            step,
            simulated_at.isoformat(),
            room_id,
            f"{state.air_c:.3f}",
            f"{state.relative_humidity_pct():.2f}",
            f"{state.co2_ppm:.1f}",
            f"{state.pm25_ugm3:.2f}",
            "open" if result.window_open else "closed",
            result.headcount,
            _state(devices.ac_on),
            f"{devices.ac_setpoint_c:.1f}",
            f"{energy['ac']:.3f}",
            _state(devices.vent_on) if has_vent else "",
            f"{energy['vent']:.3f}" if has_vent else "",
            _state(devices.purifier_on),
            f"{energy['purifier']:.3f}",
        ])
        self.rows += 1
