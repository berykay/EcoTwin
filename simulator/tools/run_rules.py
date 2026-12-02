"""Run a Scenario under EcoTwin's Rule-based control, offline, and write its Evaluation Log.

    python -m tools.run_rules --scenario ml-s2 --run-id ml-s2 --data-dir ../data/generated/ml-scenarios

Training data for the occupancy model. A Baseline Run (tools.run_baseline) drives
the devices by the fixed office schedule; in a Twin Run EcoTwin switches the
ventilation unit at 900/700 ppm and the air conditioner with the occupancy, so the
CO2 and temperature traces the model sees live differ from the baseline's. This
tool replays those rules in process (no broker, no backend; docs/contracts/
control-interpretations.md, UR-CT-01..07, UR-WN-03, UR-CN-06), with the true Room
state in place of the measured one and the true Headcount in place of the
occupancy estimate: it is a data generator, not EcoTwin. The log says
``run_type: rules`` so it is never mistaken for a run of the real system.
"""

from __future__ import annotations

import argparse
import sys
from datetime import timedelta
from pathlib import Path

from generators.evaluation_log import EvaluationLog, log_path
from models import floor
from models.hvac import DeviceStates
from scenarios.loader import DEFAULT_DATA_DIR, ScenarioError, load_scenario

SETPOINT_C = 22.0
CO2_ON_PPM, CO2_OFF_PPM = 900.0, 700.0        # UR-CT-04, UR-CT-05
PM_ON, PM_OFF = 15.0, 10.0                    # UR-CT-06, UR-CT-07
LOW_HOLD = timedelta(minutes=10)              # UR-CT-05, UR-CT-07
AC_MIN_GAP = timedelta(minutes=10)            # UR-CN-06
PRECONDITION = timedelta(minutes=30)          # UR-CT-03
WINDOW_AC_OFF_AFTER = timedelta(minutes=5)    # UR-WN-03
STEP = timedelta(minutes=1)


class RuleController:
    """EcoTwin's rule-based decisions for one Room, from the previous step's true state."""

    def __init__(self, room_id, classes):
        self.room_id = room_id
        self.classes = [(c["class_start"], c["class_end"]) for c in classes if c["classroom"] == room_id]
        self.devices = DeviceStates(ac_on=False, ac_setpoint_c=SETPOINT_C, vent_on=False, purifier_on=False)
        self.ac_changed_at = None
        self.low_co2_since = None
        self.low_pm_since = None
        self.window_open_since = None

    def _class_soon(self, now):
        return any(now <= start <= now + PRECONDITION for start, _ in self.classes)

    def decide(self, now, result):
        """Device states for the step starting at ``now`` from the previous step's result."""
        if result is None:
            return self.devices
        state, people, window = result.state, result.headcount, result.window_open
        occupied = people > 0
        if window:
            self.window_open_since = self.window_open_since or now
        else:
            self.window_open_since = None

        # AC: on while occupied or 30 min before a class, standby while unoccupied; off after
        # 5 min of an open window; a change waits for the 10 min rule.
        want_ac = occupied or self._class_soon(now)
        if self.window_open_since is not None and now - self.window_open_since >= WINDOW_AC_OFF_AFTER:
            want_ac = False
        ac_on = self.devices.ac_on
        if want_ac != ac_on and (self.ac_changed_at is None or now - self.ac_changed_at >= AC_MIN_GAP):
            ac_on, self.ac_changed_at = want_ac, now

        # Ventilation: on above 900 ppm in an occupied room, standby after 10 min below 700
        # or when unoccupied.
        self.low_co2_since = (self.low_co2_since or now) if state.co2_ppm < CO2_OFF_PPM else None
        vent_on = self.devices.vent_on
        if not occupied:
            vent_on = False
        elif state.co2_ppm > CO2_ON_PPM:
            vent_on = True
        elif vent_on and self.low_co2_since is not None and now - self.low_co2_since >= LOW_HOLD:
            vent_on = False

        # Purifier: on above 15 ug/m3 in an occupied room, standby after 10 min below 10 or unoccupied.
        self.low_pm_since = (self.low_pm_since or now) if state.pm25_ugm3 < PM_OFF else None
        purifier_on = self.devices.purifier_on
        if not occupied:
            purifier_on = False
        elif state.pm25_ugm3 > PM_ON:
            purifier_on = True
        elif purifier_on and self.low_pm_since is not None and now - self.low_pm_since >= LOW_HOLD:
            purifier_on = False

        self.devices = DeviceStates(ac_on=ac_on, ac_setpoint_c=SETPOINT_C, vent_on=vent_on,
                                    purifier_on=purifier_on)
        return self.devices


def run_rules(scenario, run_id, path, steps=None):
    """Run the rules over the Scenario and write the log to ``path``; returns the row count."""
    controllers = {room: RuleController(room, scenario.timetable) for room in scenario.room_ids}
    last = {room: None for room in scenario.room_ids}

    def device_states(room_id, params, step_start):
        return controllers[room_id].decide(step_start, last[room_id])

    with EvaluationLog(path, run_id, scenario, run_type="rules") as log:
        for step, simulated_at, results in floor.run_steps(scenario, device_states, steps):
            for room, result in results.items():
                log.write(step, simulated_at, room, result)
                last[room] = result
    return log.rows


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--scenario", default="mock-w46")
    parser.add_argument("--run-id", default="rules-w46")
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    args = parser.parse_args()
    try:
        scenario = load_scenario(args.scenario, args.data_dir)
    except ScenarioError as exc:
        print(f"scenario error: {exc}", file=sys.stderr)
        return 2
    path = log_path(args.data_dir, args.run_id)
    rows = run_rules(scenario, args.run_id, path)
    print(f"{path}: {rows} rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
