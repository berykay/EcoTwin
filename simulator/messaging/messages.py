"""JSON bodies of IF-01 to IF-06 that the simulator publishes (contract section 5).

Each function returns a dict; the caller encodes it as JSON. message_id comes
from MessageIds, a counter per run, so the same Scenario always gives the same ids.
"""

SCHEMA_VERSION = 1

# Sensor of each quantity (contract section 1): .th temperature/humidity, .aq air quality.
SENSOR_OF = {
    "temperature_c": "th",
    "relative_humidity_pct": "th",
    "co2_ppm": "aq",
    "pm25_ugm3": "aq",
}


class MessageIds:
    """m-0000001, m-0000002 ... for data messages; s-0000001 ... for status messages."""

    def __init__(self):
        self.data = 0
        self.status = 0

    def next_data(self):
        self.data += 1
        return f"m-{self.data:07d}"

    def next_status(self):
        self.status += 1
        return f"s-{self.status:07d}"


def _header(ids, run_id, step, simulated_at):
    return {"schema_version": SCHEMA_VERSION, "run_id": run_id, "message_id": ids.next_data(),
            "step": step, "simulated_at": simulated_at.isoformat()}


def telemetry(ids, run_id, room_id, step, simulated_at, readings):
    """IF-01: the readings {quantity: value} of one Room at the end of a step."""
    body = _header(ids, run_id, step, simulated_at)
    body["room_id"] = room_id
    body["samples"] = [
        {"sensor_id": f"{room_id}.{SENSOR_OF[quantity]}", "quantity": quantity, "value": value}
        for quantity, value in readings.items()
    ]
    return body


def actuators(ids, run_id, room_id, step, simulated_at, window_open, devices, energy_wh):
    """IF-02: Operating State, Setpoint and energy (whole Wh) of every Actuator of a Room.

    energy_wh: {"ac": int, "vent": int or None, "purifier": int}; None = no such device.
    """
    def entry(kind, on, setpoint, energy):
        return {"actuator_id": f"{room_id}.{kind}", "operating_state": "on" if on else "standby",
                "setpoint_c": setpoint, "energy_wh": energy, "last_command_id": None}

    devices_list = [entry("ac", devices.ac_on, devices.ac_setpoint_c, energy_wh["ac"])]
    if energy_wh["vent"] is not None:
        devices_list.append(entry("vent", devices.vent_on, None, energy_wh["vent"]))
    devices_list.append(entry("purifier", devices.purifier_on, None, energy_wh["purifier"]))

    body = _header(ids, run_id, step, simulated_at)
    body["room_id"] = room_id
    body["window_state"] = "open" if window_open else "closed"
    body["actuators"] = devices_list
    return body


def window(ids, run_id, room_id, step, simulated_at, window_open):
    """IF-03: Window State of one Room at `simulated_at`."""
    body = _header(ids, run_id, step, simulated_at)
    body["room_id"] = room_id
    body["window_state"] = "open" if window_open else "closed"
    return body


def clock(ids, run_id, step, simulated_at, speed_up, data_messages):
    """IF-04: the last message of a step."""
    body = _header(ids, run_id, step, simulated_at)
    body["speed_up"] = speed_up
    body["data_messages"] = data_messages
    return body


def status(ids, run_id, state, reason=None, request_id=None):
    """IF-06 status: running, finished, rejected or failed."""
    return {"schema_version": SCHEMA_VERSION, "run_id": run_id, "message_id": ids.next_status(),
            "request_id": request_id, "state": state, "reason": reason}
