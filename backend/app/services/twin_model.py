"""The digital twin's own single-zone room model used for what-if forecasts.

This is deliberately a separate copy of the equations the simulator uses (the
simulator stands in for the physical room; the twin must be free to diverge from
it once it is tuned against measurements). Contract: docs/contracts/simulation-v1.md.

The room is one well-mixed air volume:

    CO2   V * dC/dt = Q * (C_out - C) + G * 1e6
    Heat  Cth * dT/dt = H * (T_out - T) + P

Inputs are held constant during each minute, so every minute is advanced with the
exact solution x(t + dt) = x_eq + (x - x_eq) * exp(-dt / tau). The model is
illustrative and not calibrated; results are predictions, not measurements.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace

MODEL_ID = "twin-single-zone-v1"
ROOM_ID = "classroom-1"

AIR_DENSITY_KG_M3 = 1.2
AIR_HEAT_CAPACITY_J_KGK = 1005.0

CO2_COMPLIANCE_PPM = 1000.0
CO2_ALERT_PPM = 1200.0
COMFORT_MIN_C = 20.0
COMFORT_MAX_C = 24.0

STEP_SECONDS = 60.0


@dataclass(frozen=True)
class TwinParameters:
    """Model parameters. Units are part of every name."""

    volume_m3: float = 240.0
    outdoor_co2_ppm: float = 420.0
    # Air changes per hour (1/h): leaks (always), ventilation unit, open window.
    infiltration_ach: float = 0.5
    fan_ach: float = 5.5
    # Share of exhaust heat the ventilation unit returns; window air gets none.
    fan_heat_recovery: float = 0.7
    window_ach: float = 3.0
    co2_per_person_l_s: float = 0.0052
    sensible_heat_per_person_w: float = 75.0
    envelope_ua_w_k: float = 300.0
    thermal_capacity_j_k: float = 2.0e6


@dataclass(frozen=True)
class Inputs:
    """Room inputs held constant for one minute."""

    people: int = 24
    ventilation_on: bool = False
    window_open: bool = False
    outdoor_temperature_c: float = 12.0
    heating_w: float = 2460.0


DEFAULT_PARAMETERS = TwinParameters()
DEFAULT_INPUTS = Inputs()


@dataclass(frozen=True)
class Equilibrium:
    co2_ppm: float
    co2_time_constant_s: float
    temperature_c: float
    temperature_time_constant_s: float


def equilibrium(params: TwinParameters, inputs: Inputs) -> Equilibrium:
    """Steady state and time constants for constant inputs."""
    to_m3_s = params.volume_m3 / 3600.0
    infiltration = params.infiltration_ach * to_m3_s
    fan = params.fan_ach * to_m3_s if inputs.ventilation_on else 0.0
    window = params.window_ach * to_m3_s if inputs.window_open else 0.0
    outdoor_air = infiltration + fan + window

    co2_source_m3_s = inputs.people * params.co2_per_person_l_s / 1000.0
    co2_eq = params.outdoor_co2_ppm + co2_source_m3_s / outdoor_air * 1e6
    co2_tau = params.volume_m3 / outdoor_air

    air_heat = AIR_DENSITY_KG_M3 * AIR_HEAT_CAPACITY_J_KGK
    loss_w_k = (
        params.envelope_ua_w_k
        + air_heat * infiltration
        + air_heat * fan * (1.0 - params.fan_heat_recovery)
        + air_heat * window
    )
    heat_w = inputs.heating_w + inputs.people * params.sensible_heat_per_person_w
    temperature_eq = inputs.outdoor_temperature_c + heat_w / loss_w_k
    temperature_tau = params.thermal_capacity_j_k / loss_w_k
    return Equilibrium(co2_eq, co2_tau, temperature_eq, temperature_tau)


def step(
    params: TwinParameters,
    co2_ppm: float,
    temperature_c: float,
    inputs: Inputs,
    dt_seconds: float = STEP_SECONDS,
) -> tuple[float, float]:
    """Advance (co2_ppm, temperature_c) by dt_seconds with constant inputs."""
    eq = equilibrium(params, inputs)
    co2_decay = math.exp(-dt_seconds / eq.co2_time_constant_s)
    temperature_decay = math.exp(-dt_seconds / eq.temperature_time_constant_s)
    return (
        eq.co2_ppm + (co2_ppm - eq.co2_ppm) * co2_decay,
        eq.temperature_c + (temperature_c - eq.temperature_c) * temperature_decay,
    )


def _inputs_at(minute: int, baseline: Inputs, changes) -> Inputs:
    """Inputs for the interval [minute, minute + 1); later changes win."""
    current = baseline
    for change in changes:
        if change["from_minute"] <= minute < change["to_minute"]:
            overrides = {k: v for k, v in change.items() if k in _INPUT_FIELDS and v is not None}
            current = replace(current, **overrides)
    return current


_INPUT_FIELDS = frozenset(Inputs.__dataclass_fields__)


def _run(params, start_co2, start_temperature, minutes, baseline, changes):
    co2, temperature = start_co2, start_temperature
    points = [{"minute": 0, "co2_ppm": round(co2, 1), "temperature_c": round(temperature, 2)}]
    for minute in range(minutes):
        co2, temperature = step(params, co2, temperature, _inputs_at(minute, baseline, changes))
        points.append(
            {"minute": minute + 1, "co2_ppm": round(co2, 1), "temperature_c": round(temperature, 2)}
        )
    return {"points": points, "summary": summarize(points)}


def summarize(points: list[dict]) -> dict:
    """Summarise minutes 1..N of the (already rounded) points."""
    counted = points[1:]
    co2 = [p["co2_ppm"] for p in counted]
    temp = [p["temperature_c"] for p in counted]
    return {
        "max_co2_ppm": max(co2),
        "end_co2_ppm": co2[-1],
        "minutes_above_co2_compliance": sum(1 for v in co2 if v > CO2_COMPLIANCE_PPM),
        "minutes_above_co2_alert": sum(1 for v in co2 if v > CO2_ALERT_PPM),
        "min_temperature_c": min(temp),
        "max_temperature_c": max(temp),
        "end_temperature_c": temp[-1],
        "minutes_outside_comfort": sum(1 for v in temp if v < COMFORT_MIN_C or v > COMFORT_MAX_C),
    }


def forecast(
    start: tuple[float, float],
    minutes: int,
    baseline_inputs: Inputs,
    changes: list[dict],
    params: TwinParameters = DEFAULT_PARAMETERS,
) -> dict:
    """Deterministic baseline and variant trajectories.

    ``start`` is (co2_ppm, temperature_c). Each change is a dict with
    ``from_minute``, ``to_minute`` and any of the Inputs fields; it applies to
    minutes ``from_minute <= m < to_minute``.
    """
    start_co2, start_temperature = start
    return {
        "baseline": _run(params, start_co2, start_temperature, minutes, baseline_inputs, []),
        "variant": _run(params, start_co2, start_temperature, minutes, baseline_inputs, changes),
    }
