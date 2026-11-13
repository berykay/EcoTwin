"""JSON bodies of IF-01 to IF-06 (docs/contracts/simulator-v1.md, section 5).

Builders return plain dicts in the field order of the contract. Parsers take a
raw MQTT payload, check it against the contract and return a frozen dataclass,
or raise MessageError. Values are published as given: rounding a reading to
its sensor resolution belongs to the sensor model, not to this module.
"""

import json
import math
from dataclasses import dataclass
from datetime import datetime, timedelta

from messaging import topics

SCHEMA_VERSION = 1
STEP_SECONDS = 60
WINDOW_REPEAT_SECONDS = 5
MAX_PAYLOAD_BYTES = 16384
MAX_TEXT_LENGTH = 64

QUANTITIES = ("temperature_c", "relative_humidity_pct", "co2_ppm", "pm25_ugm3")
OPERATING_STATES = ("on", "standby")
WINDOW_STATES = ("open", "closed")
ROLES = ("student", "professor")
COMMAND_SOURCES = ("twin", "override", "schedule")
RUN_TYPES = ("twin", "baseline")
RUN_STATES = ("running", "paused", "finished", "rejected", "failed")
ACTIONS = ("start", "stop", "pause", "resume", "fast_forward")
# Pause, resume and fast-forward act on the running Twin Run only.
RUN_ACTIONS = ("stop", "pause", "resume", "fast_forward")
SPEED_UP_RANGE = (1, 600)


class MessageError(ValueError):
    """An incoming message that does not follow the contract.

    request_id is set for a run-control request whose id could still be read,
    so that the request can be answered with a rejection.
    """

    def __init__(self, reason, request_id=None, run_id=None):
        super().__init__(reason)
        self.request_id = request_id
        self.run_id = run_id


class MessageIds:
    """Sequential message ids within one run: m-0000001, m-0000002, ..."""

    def __init__(self, prefix="m"):
        self._prefix = prefix
        self._last = 0

    def next(self):
        self._last += 1
        return f"{self._prefix}-{self._last:07d}"


# ---------------------------------------------------------------- time

def iso(moment):
    """ISO 8601 with the time-zone offset, to the second."""
    if moment.tzinfo is None or moment.utcoffset() is None:
        raise ValueError("simulated time must be timezone-aware")
    return moment.isoformat(timespec="seconds")


def step_start(t0, step):
    """Start of step k: t0 + 60 k seconds."""
    return t0 + timedelta(seconds=STEP_SECONDS * step)


def step_end(t0, step):
    """End of step k, the simulated_at of its telemetry, actuator and clock messages."""
    return step_start(t0, step + 1)


# ---------------------------------------------------------------- builders

@dataclass(frozen=True)
class ActuatorReport:
    """One entry of the actuators list of IF-02."""

    actuator_id: str
    operating_state: str
    setpoint_c: object  # float for an air conditioner, None otherwise
    energy_wh: int
    last_command_id: object = None


def _base(run_id, message_id):
    return {"schema_version": SCHEMA_VERSION, "run_id": run_id, "message_id": message_id}


def _check(value, allowed, name):
    if value not in allowed:
        raise ValueError(f"{name} must be one of {', '.join(allowed)}, got {value!r}")
    return value


def telemetry(run_id, message_id, room_id, step, simulated_at, samples):
    """IF-01: every Telemetry Sample of one Room in one step; samples are (sensor_id, quantity, value)."""
    body = _base(run_id, message_id)
    body.update(room_id=room_id, step=step, simulated_at=iso(simulated_at), samples=[
        {"sensor_id": sensor_id, "quantity": _check(quantity, QUANTITIES, "quantity"), "value": value}
        for sensor_id, quantity, value in samples
    ])
    return body


def actuators(run_id, message_id, room_id, step, simulated_at, window_state, reports):
    """IF-02: Operating State, Setpoint, energy and last applied Command of every Actuator of a Room."""
    body = _base(run_id, message_id)
    body.update(room_id=room_id, step=step, simulated_at=iso(simulated_at),
                window_state=_check(window_state, WINDOW_STATES, "window_state"), actuators=[
        {"actuator_id": r.actuator_id,
         "operating_state": _check(r.operating_state, OPERATING_STATES, "operating_state"),
         "setpoint_c": r.setpoint_c, "energy_wh": r.energy_wh, "last_command_id": r.last_command_id}
        for r in reports
    ])
    return body


def window(run_id, message_id, room_id, step, simulated_at, window_state):
    """IF-03: Window State of one Room."""
    body = _base(run_id, message_id)
    body.update(room_id=room_id, step=step, simulated_at=iso(simulated_at),
                window_state=_check(window_state, WINDOW_STATES, "window_state"))
    return body


def card(run_id, message_id, step, simulated_at, role, pseudonym):
    """IF-03: a Card Read Event at the building entrance; no Room, no name (UR-CN-03)."""
    body = _base(run_id, message_id)
    body.update(step=step, simulated_at=iso(simulated_at), role=_check(role, ROLES, "role"),
                pseudonym=pseudonym)
    return body


def clock(run_id, message_id, step, simulated_at, speed_up, data_messages):
    """IF-04: the last message of a step, with the number of its data messages."""
    body = _base(run_id, message_id)
    body.update(step=step, simulated_at=iso(simulated_at), speed_up=speed_up,
                data_messages=data_messages)
    return body


def status(run_id, message_id, request_id, state, reason=None):
    """IF-06: run status on ecotwin/v1/status."""
    body = _base(run_id, message_id)
    body.update(request_id=request_id, state=_check(state, RUN_STATES, "state"), reason=reason)
    return body


# EcoTwin's side, used by the fake twin and the tests.

def ack(run_id, message_id, step, commands_sent):
    """IF-04: EcoTwin acknowledges step k with the number of Commands it sent for it."""
    body = _base(run_id, message_id)
    body.update(step=step, commands_sent=commands_sent)
    return body


def command(run_id, message_id, command_id, step, actuator_id, operating_state, setpoint_c,
            source, issued_at):
    """IF-05: one Command for one Actuator."""
    body = _base(run_id, message_id)
    body.update(command_id=command_id, step=step, actuator_id=actuator_id,
                operating_state=_check(operating_state, OPERATING_STATES, "operating_state"),
                setpoint_c=setpoint_c, source=_check(source, COMMAND_SOURCES, "source"),
                issued_at=iso(issued_at))
    return body


def control_start(request_id, run_id, scenario_id, run_type, speed_up):
    """IF-06: start a run."""
    return {"schema_version": SCHEMA_VERSION, "request_id": request_id, "action": "start",
            "run_id": run_id, "scenario_id": scenario_id,
            "run_type": _check(run_type, RUN_TYPES, "run_type"), "speed_up": speed_up}


def control_stop(request_id, run_id):
    """IF-06: stop a run."""
    return {"schema_version": SCHEMA_VERSION, "request_id": request_id, "action": "stop",
            "run_id": run_id}


def control_pause(request_id, run_id):
    """IF-06: hold the Twin Run at the next step boundary."""
    return {"schema_version": SCHEMA_VERSION, "request_id": request_id, "action": "pause",
            "run_id": run_id}


def control_resume(request_id, run_id):
    """IF-06: continue a paused Twin Run."""
    return {"schema_version": SCHEMA_VERSION, "request_id": request_id, "action": "resume",
            "run_id": run_id}


def control_fast_forward(request_id, run_id, until_step):
    """IF-06: run the Twin Run without the 60 / Speed-up minimum step time until until_step."""
    return {"schema_version": SCHEMA_VERSION, "request_id": request_id, "action": "fast_forward",
            "run_id": run_id, "until_step": until_step}


# ---------------------------------------------------------------- one step

@dataclass(frozen=True)
class RoomFrame:
    """What one Room publishes in one step.

    window_at_start is the Window State at second 0 of the step; window_changes
    are (second, new state) inside the step, 0 < second < 60, in increasing order.
    """

    room_id: str
    samples: tuple
    reports: tuple
    window_at_start: str
    window_changes: tuple = ()


@dataclass(frozen=True)
class CardRead:
    """A Card Read Event at a second (0-59) of the step."""

    second: int
    role: str
    pseudonym: str


@dataclass(frozen=True)
class StepFrame:
    step: int
    rooms: tuple
    cards: tuple = ()


def _window_timeline(room):
    """(second, state) of every window message of a Room: seconds 0, 5, ..., 55 and every change."""
    _check(room.window_at_start, WINDOW_STATES, "window_at_start")
    previous = 0
    for second, state in room.window_changes:
        if not (isinstance(second, int) and previous < second < STEP_SECONDS):
            raise ValueError(f"{room.room_id}: window changes must be at increasing seconds 1-59")
        _check(state, WINDOW_STATES, "window state")
        previous = second
    seconds = sorted(set(range(0, STEP_SECONDS, WINDOW_REPEAT_SECONDS))
                     | {s for s, _ in room.window_changes})
    timeline, state, changes = [], room.window_at_start, list(room.window_changes)
    for second in seconds:
        while changes and changes[0][0] <= second:
            state = changes.pop(0)[1]
        timeline.append((second, state))
    return timeline


def build_step(run_id, ids, t0, frame, speed_up):
    """All messages of one step in publishing order (contract sections 5 and 6).

    Window and card events come first, by time; then the telemetry and actuator
    message of each Room; the clock is last and counts the others. Returns a
    list of (topic, body).
    """
    start, end = step_start(t0, frame.step), step_end(t0, frame.step)
    events = []  # (second, kind order, index, build)
    for room in frame.rooms:
        for second, state in _window_timeline(room):
            events.append((second, 0, len(events), ("window", room.room_id, state)))
    for read in frame.cards:
        if not (isinstance(read.second, int) and 0 <= read.second < STEP_SECONDS):
            raise ValueError("card reads must be at seconds 0-59 of the step")
        events.append((read.second, 1, len(events), ("card", read.role, read.pseudonym)))

    out = []
    for second, _, _, event in sorted(events):
        at = start + timedelta(seconds=second)
        if event[0] == "window":
            _, room_id, state = event
            out.append((topics.window(run_id, room_id),
                        window(run_id, ids.next(), room_id, frame.step, at, state)))
        else:
            _, role, pseudonym = event
            out.append((topics.card(run_id),
                        card(run_id, ids.next(), frame.step, at, role, pseudonym)))
    for room in frame.rooms:
        end_state = room.window_changes[-1][1] if room.window_changes else room.window_at_start
        out.append((topics.telemetry(run_id, room.room_id),
                    telemetry(run_id, ids.next(), room.room_id, frame.step, end, room.samples)))
        out.append((topics.actuators(run_id, room.room_id),
                    actuators(run_id, ids.next(), room.room_id, frame.step, end, end_state, room.reports)))
    out.append((topics.clock(run_id),
                clock(run_id, ids.next(), frame.step, end, speed_up, data_messages=len(out))))
    return out


# ---------------------------------------------------------------- parsers

@dataclass(frozen=True)
class Ack:
    run_id: str
    message_id: str
    step: int
    commands_sent: int


@dataclass(frozen=True)
class Command:
    run_id: str
    message_id: str
    command_id: str
    step: int
    actuator_id: str
    operating_state: str
    setpoint_c: object  # float or None
    source: str
    issued_at: datetime

    @property
    def effect(self):
        """What the Command does; a resend with a later step or message id has the same effect."""
        return (self.actuator_id, self.operating_state, self.setpoint_c, self.source)


@dataclass(frozen=True)
class ControlRequest:
    request_id: str
    action: str
    run_id: str
    scenario_id: object = None  # start only
    run_type: object = None     # start only
    speed_up: object = None     # start only; None allowed for a Baseline Run
    until_step: object = None   # fast_forward only


def decode(payload):
    """JSON object of a payload with schema_version 1, or MessageError."""
    if isinstance(payload, str):
        payload = payload.encode("utf-8")
    if not isinstance(payload, (bytes, bytearray)) or len(payload) > MAX_PAYLOAD_BYTES:
        raise MessageError("payload missing or larger than 16 KiB")
    try:
        body = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise MessageError("payload is not JSON") from exc
    if not isinstance(body, dict):
        raise MessageError("payload is not a JSON object")
    if type(body.get("schema_version")) is not int or body["schema_version"] != SCHEMA_VERSION:
        raise MessageError("schema_version must be 1")
    return body


def _text(body, name):
    value = body.get(name)
    if not isinstance(value, str) or not 0 < len(value) <= MAX_TEXT_LENGTH:
        raise MessageError(f"{name} must be a text of 1-{MAX_TEXT_LENGTH} characters")
    return value


def _id(body, name):
    value = body.get(name)
    if not topics.is_valid_id(value):
        raise MessageError(f"{name} must match [A-Za-z0-9._-]{{1,64}}")
    return value


def _int(body, name, low, high=None):
    value = body.get(name)
    if type(value) is not int or value < low or (high is not None and value > high):
        raise MessageError(f"{name} must be an integer of at least {low}"
                           + (f" and at most {high}" if high is not None else ""))
    return value


def _choice(body, name, allowed):
    value = body.get(name)
    if value not in allowed:
        raise MessageError(f"{name} must be one of {', '.join(allowed)}")
    return value


def parse_time(value, name="time"):
    """Timezone-aware datetime of an ISO 8601 text, or MessageError."""
    if not isinstance(value, str):
        raise MessageError(f"{name} must be an ISO 8601 time")
    try:
        # Python 3.10 does not read a trailing Z.
        moment = datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith("Z") else value)
    except ValueError as exc:
        raise MessageError(f"{name} must be an ISO 8601 time") from exc
    if moment.tzinfo is None or moment.utcoffset() is None:
        raise MessageError(f"{name} must carry a time-zone offset")
    return moment


def _time(body, name):
    return parse_time(body.get(name), name)


def parse_ack(payload):
    """IF-04 acknowledgement."""
    body = decode(payload)
    return Ack(run_id=_id(body, "run_id"), message_id=_text(body, "message_id"),
               step=_int(body, "step", 0), commands_sent=_int(body, "commands_sent", 0))


def parse_command(payload, topic=None):
    """IF-05 Command; with a topic, its room and actuator must match the body."""
    body = decode(payload)
    run_id = _id(body, "run_id")
    actuator_id = _id(body, "actuator_id")
    setpoint = body.get("setpoint_c")
    if setpoint is not None:
        if type(setpoint) not in (int, float) or not math.isfinite(setpoint):
            raise MessageError("setpoint_c must be a number or null")
        if not actuator_id.endswith(".ac"):
            raise MessageError("setpoint_c is only allowed for an air conditioner")
        setpoint = float(setpoint)
    if topic is not None:
        parts = topics.parse_command(topic)
        if parts is None:
            raise MessageError("not a Command topic")
        topic_run, topic_room, topic_actuator = parts
        if topic_run != run_id or topic_actuator != actuator_id \
                or not actuator_id.startswith(topic_room + "."):
            raise MessageError("topic and body name different Actuators or runs")
    return Command(run_id=run_id, message_id=_text(body, "message_id"),
                   command_id=_text(body, "command_id"), step=_int(body, "step", 0),
                   actuator_id=actuator_id,
                   operating_state=_choice(body, "operating_state", OPERATING_STATES),
                   setpoint_c=setpoint, source=_choice(body, "source", COMMAND_SOURCES),
                   issued_at=_time(body, "issued_at"))


def parse_control(payload):
    """IF-06 run-control request. A MessageError carries the request_id when it is readable."""
    body = decode(payload)
    request_id = body.get("request_id")
    if not isinstance(request_id, str) or not 0 < len(request_id) <= MAX_TEXT_LENGTH:
        raise MessageError("request_id must be a text of 1-64 characters")
    run_id = body.get("run_id") if topics.is_valid_id(body.get("run_id")) else None
    try:
        action = _choice(body, "action", ACTIONS)
        run_id = _id(body, "run_id")
        if action == "fast_forward":
            return ControlRequest(request_id=request_id, action=action, run_id=run_id,
                                  until_step=_int(body, "until_step", 1))
        if action in RUN_ACTIONS:
            return ControlRequest(request_id=request_id, action=action, run_id=run_id)
        scenario_id = _id(body, "scenario_id")
        run_type = _choice(body, "run_type", RUN_TYPES)
        speed_up = body.get("speed_up")
        if run_type == "twin" or speed_up is not None:
            speed_up = _int(body, "speed_up", *SPEED_UP_RANGE)
        return ControlRequest(request_id=request_id, action=action, run_id=run_id,
                              scenario_id=scenario_id, run_type=run_type, speed_up=speed_up)
    except MessageError as exc:
        raise MessageError(str(exc), request_id=request_id, run_id=run_id) from None
