"""Topics and message bodies of the simulator-v1 contract (sections 3-5).

Parsers turn MQTT payloads into small dataclasses and raise MessageError for a
broken format; the builders return the bodies EcoTwin publishes.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any

PREFIX = "ecotwin/v1"
CONTROL = f"{PREFIX}/control"
STATUS = f"{PREFIX}/status"
SCHEMA_VERSION = 1

# One subscription per kind of floor message, for every run.
FLOOR_SUBSCRIPTIONS = (
    f"{PREFIX}/+/telemetry/+",
    f"{PREFIX}/+/actuators/+",
    f"{PREFIX}/+/events/window/+",
    f"{PREFIX}/+/events/card",
    f"{PREFIX}/+/clock",
)

_ID = re.compile(r"[A-Za-z0-9._-]{1,64}")
QUANTITIES = ("temperature_c", "relative_humidity_pct", "co2_ppm", "pm25_ugm3")
OPERATING_STATES = ("on", "standby")
WINDOW_STATES = ("open", "closed")
ROLES = ("student", "professor")
RUN_STATES = ("running", "paused", "finished", "rejected", "failed")


class MessageError(ValueError):
    """A payload that does not follow the contract; it is logged and dropped."""


def is_valid_id(value: Any) -> bool:
    return isinstance(value, str) and _ID.fullmatch(value) is not None


def floor_topic(topic: str) -> tuple[str, str] | None:
    """(run_id, kind) of a floor topic: kind is telemetry, actuators, window, card or clock."""
    parts = topic.split("/")
    if len(parts) < 4 or "/".join(parts[:2]) != PREFIX or not is_valid_id(parts[2]):
        return None
    rest = parts[3:]
    if rest[0] in ("telemetry", "actuators") and len(rest) == 2:
        return parts[2], rest[0]
    if rest == ["clock"]:
        return parts[2], "clock"
    if rest[0] == "events" and rest[1:2] == ["window"] and len(rest) == 3:
        return parts[2], "window"
    if rest == ["events", "card"]:
        return parts[2], "card"
    return None


def command_topic(run_id: str, actuator_id: str) -> str:
    room_id = actuator_id.rsplit(".", 1)[0]
    return f"{PREFIX}/{run_id}/commands/{room_id}/{actuator_id}"


def ack_topic(run_id: str) -> str:
    return f"{PREFIX}/{run_id}/clock/ack"


# ---------------------------------------------------------------- parsed messages

@dataclass(frozen=True)
class Sample:
    sensor_id: str
    quantity: str
    value: float


@dataclass(frozen=True)
class ActuatorReport:
    actuator_id: str
    operating_state: str
    setpoint_c: float | None
    energy_wh: float
    last_command_id: str | None


@dataclass(frozen=True)
class FloorMessage:
    """One data or clock message of a step."""

    kind: str                      # telemetry, actuators, window, card, clock
    run_id: str
    message_id: str
    step: int
    simulated_at: datetime
    room_id: str | None = None
    samples: tuple[Sample, ...] = ()
    reports: tuple[ActuatorReport, ...] = ()
    window_state: str | None = None
    role: str | None = None
    pseudonym: str | None = None
    data_messages: int | None = None     # clock only
    speed_up: int | None = None          # clock only


@dataclass(frozen=True)
class Status:
    run_id: str
    message_id: str
    request_id: str | None
    state: str
    reason: str | None


def decode(payload: bytes | str) -> dict[str, Any]:
    try:
        body = json.loads(payload)
    except (ValueError, UnicodeDecodeError) as exc:
        raise MessageError(f"not JSON: {exc}") from exc
    if not isinstance(body, dict):
        raise MessageError("body is not a JSON object")
    if body.get("schema_version") != SCHEMA_VERSION:
        raise MessageError(f"schema_version must be {SCHEMA_VERSION}")
    return body


def _id(body: dict, name: str) -> str:
    value = body.get(name)
    if not is_valid_id(value):
        raise MessageError(f"{name} is missing or invalid")
    return value


def _int(body: dict, name: str, low: int = 0) -> int:
    value = body.get(name)
    if not isinstance(value, int) or isinstance(value, bool) or value < low:
        raise MessageError(f"{name} must be an integer >= {low}")
    return value


def _number(value: Any, name: str) -> float:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise MessageError(f"{name} must be a number")
    return float(value)


def _choice(value: Any, allowed: tuple[str, ...], name: str) -> str:
    if value not in allowed:
        raise MessageError(f"{name} must be one of {', '.join(allowed)}")
    return value


def _time(body: dict, name: str = "simulated_at") -> datetime:
    value = body.get(name)
    try:
        moment = datetime.fromisoformat(value)
    except (TypeError, ValueError) as exc:
        raise MessageError(f"{name} is not an ISO 8601 time") from exc
    if moment.tzinfo is None:
        raise MessageError(f"{name} has no time zone")
    return moment


def parse_floor(topic: str, payload: bytes | str) -> FloorMessage:
    """Parse a floor message; the run and the room in the topic must match the body."""
    where = floor_topic(topic)
    if where is None:
        raise MessageError(f"not a floor topic: {topic}")
    run_id, kind = where
    body = decode(payload)
    if body.get("run_id") != run_id:
        raise MessageError("run_id of the body differs from the topic")
    common = {"kind": kind, "run_id": run_id, "message_id": _id(body, "message_id"),
              "step": _int(body, "step"), "simulated_at": _time(body)}
    if kind in ("telemetry", "actuators", "window"):
        room_id = _id(body, "room_id")
        if topic.rsplit("/", 1)[1] != room_id:
            raise MessageError("room_id of the body differs from the topic")
        common["room_id"] = room_id
    if kind == "telemetry":
        samples = body.get("samples")
        if not isinstance(samples, list):
            raise MessageError("samples must be a list")
        parsed = []
        for s in samples:
            if not isinstance(s, dict):
                raise MessageError("a sample is not an object")
            parsed.append(Sample(_id(s, "sensor_id"), _choice(s.get("quantity"), QUANTITIES, "quantity"),
                                 _number(s.get("value"), "value")))
        return FloorMessage(samples=tuple(parsed), **common)
    if kind == "actuators":
        reports = body.get("actuators")
        if not isinstance(reports, list):
            raise MessageError("actuators must be a list")
        parsed = []
        for r in reports:
            if not isinstance(r, dict):
                raise MessageError("an actuator report is not an object")
            setpoint = r.get("setpoint_c")
            last = r.get("last_command_id")
            parsed.append(ActuatorReport(
                _id(r, "actuator_id"), _choice(r.get("operating_state"), OPERATING_STATES, "operating_state"),
                None if setpoint is None else _number(setpoint, "setpoint_c"),
                _number(r.get("energy_wh"), "energy_wh"),
                last if isinstance(last, str) and last else None))
        return FloorMessage(reports=tuple(parsed),
                            window_state=_choice(body.get("window_state"), WINDOW_STATES, "window_state"),
                            **common)
    if kind == "window":
        return FloorMessage(window_state=_choice(body.get("window_state"), WINDOW_STATES, "window_state"),
                            **common)
    if kind == "card":
        return FloorMessage(role=_choice(body.get("role"), ROLES, "role"), pseudonym=_id(body, "pseudonym"),
                            **common)
    return FloorMessage(data_messages=_int(body, "data_messages"), speed_up=_int(body, "speed_up", 1), **common)


def parse_status(payload: bytes | str) -> Status:
    body = decode(payload)
    request_id = body.get("request_id")
    reason = body.get("reason")
    return Status(_id(body, "run_id"), _id(body, "message_id"),
                  request_id if isinstance(request_id, str) else None,
                  _choice(body.get("state"), RUN_STATES, "state"),
                  reason if isinstance(reason, str) else None)


# ---------------------------------------------------------------- bodies EcoTwin publishes

def ack(run_id: str, step: int, commands_sent: int) -> dict[str, Any]:
    return {"schema_version": SCHEMA_VERSION, "run_id": run_id, "message_id": f"a-{step:07d}",
            "step": step, "commands_sent": commands_sent}


def command(run_id: str, message_id: str, command_id: str, step: int, actuator_id: str,
            operating_state: str, setpoint_c: float | None, source: str, issued_at: datetime) -> dict[str, Any]:
    return {"schema_version": SCHEMA_VERSION, "run_id": run_id, "message_id": message_id,
            "command_id": command_id, "step": step, "actuator_id": actuator_id,
            "operating_state": operating_state, "setpoint_c": setpoint_c, "source": source,
            "issued_at": issued_at.isoformat()}


def control_start(request_id: str, run_id: str, scenario_id: str, run_type: str, speed_up: int) -> dict[str, Any]:
    return {"schema_version": SCHEMA_VERSION, "request_id": request_id, "action": "start", "run_id": run_id,
            "scenario_id": scenario_id, "run_type": run_type, "speed_up": speed_up}


def control_stop(request_id: str, run_id: str) -> dict[str, Any]:
    return {"schema_version": SCHEMA_VERSION, "request_id": request_id, "action": "stop", "run_id": run_id}


def control_pause(request_id: str, run_id: str) -> dict[str, Any]:
    return {"schema_version": SCHEMA_VERSION, "request_id": request_id, "action": "pause", "run_id": run_id}


def control_resume(request_id: str, run_id: str) -> dict[str, Any]:
    return {"schema_version": SCHEMA_VERSION, "request_id": request_id, "action": "resume", "run_id": run_id}


def control_fast_forward(request_id: str, run_id: str, until_step: int) -> dict[str, Any]:
    return {"schema_version": SCHEMA_VERSION, "request_id": request_id, "action": "fast_forward",
            "run_id": run_id, "until_step": until_step}
