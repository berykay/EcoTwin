"""Sensor malfunctions from the Fault Scenario (faults.yaml, UR-SM-21).

Each fault names a type, a target sensor (<room_id>.th or <room_id>.aq) and the
simulated time it starts and ends. While a fault is active (start <= reading
time < end):

- sensor_spike: the sensor reports an impossible value for every quantity it
  measures (SPIKE_VALUES), which EcoTwin must reject as implausible (UR-DA-06);
- sensor_dropout: the sensor reports nothing; its samples are left out of the
  telemetry message, so EcoTwin sees a silent sensor (UR-DA-07).

A dropout hides a spike of the same sensor. The faults themselves come from the
Scenario; tools/make_mock_scenario.py draws them with a Poisson process.
"""

from dataclasses import dataclass
from datetime import datetime

SENSOR_SPIKE = "sensor_spike"
SENSOR_DROPOUT = "sensor_dropout"
SENSOR_FAULTS = (SENSOR_SPIKE, SENSOR_DROPOUT)

# What a spiking sensor reports: values a real glitch produces, outside the
# plausible indoor range where possible (RH cannot be: every 0-100 % is possible).
SPIKE_VALUES = {
    "temperature_c": -40.0,
    "relative_humidity_pct": 0.0,
    "co2_ppm": 0,
    "pm25_ugm3": 1000.0,
}


@dataclass(frozen=True)
class Fault:
    type: str          # one of SENSOR_FAULTS
    target: str        # sensor id, e.g. office-3.aq
    start: datetime
    end: datetime


def faults_of_room(faults, room_id):
    """The faults whose target is a sensor of this Room."""
    return [fault for fault in faults if fault.target.rsplit(".", 1)[0] == room_id]


def active_fault(faults, sensor_id, at):
    """The fault type acting on `sensor_id` at time `at`, or None. A dropout wins over a spike."""
    types = {f.type for f in faults if f.target == sensor_id and f.start <= at < f.end}
    if SENSOR_DROPOUT in types:
        return SENSOR_DROPOUT
    if SENSOR_SPIKE in types:
        return SENSOR_SPIKE
    return None
