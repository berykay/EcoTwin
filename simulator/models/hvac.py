"""Air conditioner, ventilation unit and air purifier (UR-SM-04, SDD Table 12):
operating states, the air flows they cause and their electrical energy.
"""

from dataclasses import dataclass

from scenarios import defaults as d


@dataclass(frozen=True)
class DeviceStates:
    """Operating State of every Actuator of one Room during one step."""

    ac_on: bool
    ac_setpoint_c: float
    vent_on: bool          # ignored in Rooms without a ventilation unit
    purifier_on: bool


def air_flows_m3_s(params, window_open, vent_on):
    """Outdoor air flows of a Room by path (m3/s)."""
    to_m3_s = params.volume_m3 / 3600
    return {
        "infiltration": params.infiltration_ach * to_m3_s,
        "window": d.WINDOW_OPEN_ACH * to_m3_s if window_open else 0.0,
        "ventilation": d.VENTILATION_FLOW_M3_H / 3600 if vent_on else 0.0,
    }


def outdoor_ua_w_k(params, flows_m3_s):
    """Heat loss to outdoors (W/K): envelope plus outdoor air.

    The ventilation unit returns VENTILATION_HEAT_RECOVERY of its exhaust heat.
    """
    air_m3_s = (flows_m3_s["infiltration"] + flows_m3_s["window"]
                + flows_m3_s["ventilation"] * (1 - d.VENTILATION_HEAT_RECOVERY))
    return params.envelope_ua_w_k + d.AIR_HEAT_W_PER_M3S * air_m3_s


def energy_wh(params, states, ac_heat_w, dt_s):
    """Electrical energy of each Actuator during the step (Wh); None if the Room has no such device."""
    hours = dt_s / 3600
    ac_w = abs(ac_heat_w) / d.AC_COP + params.ac_fan_w if states.ac_on else 0.0
    vent_w = d.VENTILATION_POWER_W if states.vent_on else 0.0
    purifier_w = d.PURIFIER_POWER_W if states.purifier_on else 0.0
    return {
        "ac": ac_w * hours,
        "vent": vent_w * hours if params.has_ventilation else None,
        "purifier": purifier_w * hours,
    }
