"""CO2 mass-balance Headcount of a Classroom (UR-OC-07, use case V).

    N = [ V * dC/dt + Q * (C - C_out) ] / G

N persons, V the Room volume (m3), C the CO2 concentration (ppm, read as a
volume fraction), C_out the outdoor concentration, Q the outdoor-air flow
(m3/s) and G the CO2 generation of one seated person (m3/s). The constants
are those of the floor model (SDD Table 12, simulator/scenarios/defaults.py):
the ventilation unit moves 1200 m3/h of outdoor air while On and leaks add
0.4 air changes per hour.

dC/dt and C are taken over the last WINDOW_MIN minutes by least squares, so
the sensor's noise (a few ppm) does not become a few persons. The result is

- unusable (None) while fewer than WINDOW_MIN valid samples exist (2B of use
  case V: the Timetable estimate stays in use);
- low confidence while the window is open, because the air flow is then
  unknown (3B), and likewise while the ventilation unit changed state inside
  the window: Q is then not one number over the slope, and the solution
  overshoots for a few minutes after the unit starts;
- clipped to the Room capacity (4B) and flagged as an anomaly when it exceeds
  the capacity by more than the method's own error: on the labelled weeks the
  mass balance is within 20 % of the Ground-Truth Headcount (the tolerance of
  UR-OC-08) but not closer, so a full class would otherwise be reported as an
  anomaly in every lesson.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Sequence

OUTDOOR_CO2_PPM = 420.0
CO2_PER_PERSON_M3_S = 5.2e-6     # 0.0052 L/s, seated adult
INFILTRATION_ACH = 0.4           # Classroom leaks, air changes per hour
VENTILATION_M3_H = 1200.0        # the ventilation unit, SDD Table 12
WINDOW_MIN = 15                  # samples in the slope; one per simulated minute
CLASSROOM_VOLUME_M3 = 210.0      # 10 x 7 x 3 m, used when the rooms table is not at hand
CAPACITY_MARGIN = 0.2            # anomaly only above capacity x (1 + margin); UR-OC-08's tolerance


@dataclass(frozen=True)
class Co2Headcount:
    headcount: int                 # persons, clipped to the capacity
    raw: float                     # the unclipped solution of the equation
    low_confidence: bool           # window open or ventilation changed: Q unknown
    capacity_exceeded: bool        # raw > capacity with Q known (anomaly, use case V 4B)


def _slope_and_mean(values: Sequence[float]) -> tuple[float, float]:
    """Least-squares slope per sample and mean of equally spaced samples."""
    n = len(values)
    t_mean = (n - 1) / 2
    v_mean = sum(values) / n
    num = sum((i - t_mean) * (v - v_mean) for i, v in enumerate(values))
    den = sum((i - t_mean) ** 2 for i in range(n))
    return num / den, v_mean


def co2_headcount(co2_ppm: Sequence[float | None], vent_on: bool | Sequence[bool], window_open: bool,
                  capacity: int, volume_m3: float = CLASSROOM_VOLUME_M3,
                  window_min: int = WINDOW_MIN) -> Co2Headcount | None:
    """Headcount from the last ``window_min`` one-minute CO2 samples (oldest first).

    ``vent_on`` is the state now, or one state per sample: then a change inside
    the window makes the result low confidence. None (not a number) when a
    sample inside the window is missing: a silent or rejected Sensor gives no
    rate of change to trust."""
    recent = list(co2_ppm)[-window_min:]
    if len(recent) < window_min or any(v is None or (isinstance(v, float) and math.isnan(v)) for v in recent):
        return None
    if isinstance(vent_on, (bool, int)):
        vent_now, vent_steady = bool(vent_on), True
    else:
        states = [bool(v) for v in list(vent_on)[-window_min:]]
        vent_now, vent_steady = (states[-1] if states else False), len(set(states)) <= 1
    slope_ppm_min, mean_ppm = _slope_and_mean([float(v) for v in recent])
    flow_m3_s = INFILTRATION_ACH * volume_m3 / 3600.0 + (VENTILATION_M3_H / 3600.0 if vent_now else 0.0)
    raw = (volume_m3 * slope_ppm_min / 60.0 * 1e-6 + flow_m3_s * (mean_ppm - OUTDOOR_CO2_PPM) * 1e-6) / CO2_PER_PERSON_M3_S
    rounded = int(round(raw))
    low_confidence = bool(window_open) or not vent_steady
    return Co2Headcount(headcount=max(0, min(rounded, int(capacity))), raw=raw, low_confidence=low_confidence,
                        capacity_exceeded=raw > int(capacity) * (1 + CAPACITY_MARGIN) and not low_confidence)
