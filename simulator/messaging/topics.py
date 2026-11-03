"""MQTT topic names of the simulator-v1 contract (SDD Table 17).

Every topic of a run starts with ``ecotwin/v1/{run_id}``; run control and
status are shared by all runs. See docs/contracts/simulator-v1.md, section 4.
"""

import re

PREFIX = "ecotwin/v1"
CONTROL = f"{PREFIX}/control"
STATUS = f"{PREFIX}/status"

# A run, room or actuator id becomes a topic level, so it must not contain the
# level separator or the MQTT wildcards.
_SEGMENT = re.compile(r"[A-Za-z0-9._-]{1,64}")


def is_valid_id(value):
    """True if value can be one topic level: a run, room or actuator id."""
    return isinstance(value, str) and _SEGMENT.fullmatch(value) is not None


def _segment(value, name):
    if not is_valid_id(value):
        raise ValueError(f"{name} must match [A-Za-z0-9._-]{{1,64}}, got {value!r}")
    return value


def _run(run_id):
    return f"{PREFIX}/{_segment(run_id, 'run_id')}"


def telemetry(run_id, room_id):
    """IF-01: all Telemetry Samples of one Room per step."""
    return f"{_run(run_id)}/telemetry/{_segment(room_id, 'room_id')}"


def actuators(run_id, room_id):
    """IF-02: Operating State, Setpoint and energy of the Actuators of one Room per step."""
    return f"{_run(run_id)}/actuators/{_segment(room_id, 'room_id')}"


def window(run_id, room_id):
    """IF-03: Window State of one Room, on change and every 5 simulated seconds."""
    return f"{_run(run_id)}/events/window/{_segment(room_id, 'room_id')}"


def card(run_id):
    """IF-03: Card Read Events at the building entrance."""
    return f"{_run(run_id)}/events/card"


def clock(run_id):
    """IF-04: the last message of every step."""
    return f"{_run(run_id)}/clock"


def clock_ack(run_id):
    """IF-04: EcoTwin's acknowledgement of a step."""
    return f"{_run(run_id)}/clock/ack"


def command(run_id, room_id, actuator_id):
    """IF-05: one Command for one Actuator."""
    return f"{_run(run_id)}/commands/{_segment(room_id, 'room_id')}/{_segment(actuator_id, 'actuator_id')}"


def commands_subscription(run_id):
    """Subscription that receives every Command of a run."""
    return f"{_run(run_id)}/commands/+/+"


def parse_command(topic):
    """Return (run_id, room_id, actuator_id) of a Command topic, or None if it is not one."""
    parts = topic.split("/") if isinstance(topic, str) else []
    if len(parts) != 6 or "/".join(parts[:2]) != PREFIX or parts[3] != "commands":
        return None
    run_id, room_id, actuator_id = parts[2], parts[4], parts[5]
    if not all(is_valid_id(p) for p in (run_id, room_id, actuator_id)):
        return None
    return run_id, room_id, actuator_id
