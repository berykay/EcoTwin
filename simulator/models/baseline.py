"""Manual Behaviour Model of a Baseline Run (UR-SM-07, contract section 7).

On weekdays every Actuator is On from 08:00 to 18:00 and the air conditioners
run at 22 C; at all other times everything is in Standby. No randomness.
"""

from models.hvac import DeviceStates

WORK_START_HOUR = 8
WORK_END_HOUR = 18
SETPOINT_C = 22.0


def manual_device_states(local_time, has_ventilation):
    """Device states for a step that starts at local_time (timezone-aware datetime)."""
    working = local_time.weekday() < 5 and WORK_START_HOUR <= local_time.hour < WORK_END_HOUR
    return DeviceStates(
        ac_on=working,
        ac_setpoint_c=SETPOINT_C,
        vent_on=working and has_ventilation,
        purifier_on=working,
    )
