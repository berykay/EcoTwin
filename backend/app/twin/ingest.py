"""DataAcquisition (SDD 3.1, Table 6): floor messages -> rows of the Alembic tables.

Messages of one step are collected in a StepBuffer and written in one
transaction when the step is complete, so a message counts as processed only
after its rows are committed (SDD 5.3). Repeated (run_id, message_id) pairs are
dropped here and, after a restart, by the UNIQUE constraints of the tables.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from datetime import timedelta
from typing import TYPE_CHECKING, Any

from app.twin.messages import FloorMessage

if TYPE_CHECKING:
    from app.twin.floor_state import StepUpdate

log = logging.getLogger(__name__)

# Plausible Range of each quantity (UR-DA-06). The URD defines the term but no
# numbers; these are the values that can occur indoors on the floor.
PLAUSIBLE_RANGE = {
    "temperature_c": (0.0, 50.0),
    "relative_humidity_pct": (0.0, 100.0),
    "co2_ppm": (350.0, 5000.0),
    "pm25_ugm3": (0.0, 500.0),
}


SENSOR_FAULT = "another quantity of the sensor is implausible in this step"


def implausible(quantity: str, value: float) -> str | None:
    low, high = PLAUSIBLE_RANGE[quantity]
    if low <= value <= high:
        return None
    return f"outside plausible range {low:g}-{high:g}"


@dataclass
class RoomState:
    """The latest known state of one Room, kept in memory for control (TwinStateManager)."""

    quantities: dict[str, float] = field(default_factory=dict)
    quantity_at: dict[str, Any] = field(default_factory=dict)
    window_state: str | None = None
    window_at: Any = None            # newest window message (Data Age, UR-WN-01)
    window_changed_at: Any = None    # when the current Window State began


@dataclass
class ActuatorStatus:
    operating_state: str
    setpoint_c: float | None
    last_command_id: str | None


@dataclass
class StepBuffer:
    """Rows and distinct message ids of one step of the active run."""

    step: int
    message_ids: set[str] = field(default_factory=set)
    expected: int | None = None          # data_messages of the clock
    clock_at: Any = None                 # simulated_at of the clock (end of the step)
    clock_wall: float | None = None      # time.monotonic() when the clock arrived
    first_wall: float = field(default_factory=time.monotonic)   # when its first message arrived
    rows: dict[str, list[dict[str, Any]]] = field(default_factory=lambda: {
        "telemetry": [], "actuator_states": [], "energy_readings": [], "window_states": [], "card_read_events": []})

    @property
    def complete(self) -> bool:
        return self.expected is not None and len(self.message_ids) >= self.expected


class DataAcquisition:
    """Validates floor messages, buffers their rows and keeps the latest state per Room."""

    def __init__(self) -> None:
        self.rooms: dict[str, RoomState] = {}
        self.actuators: dict[str, ActuatorStatus] = {}
        self.sensor_at: dict[str, Any] = {}      # newest sample of each Sensor (UR-DA-07)
        # Identifiers in the reference tables; rows naming anything else would break the
        # step's transaction on a foreign key, so they are dropped here and logged once.
        self.known: dict[str, set[str]] | None = None
        self.unknown: set[str] = set()

    def reset(self, known: dict[str, set[str]] | None = None) -> None:
        self.rooms.clear()
        self.actuators.clear()
        self.sensor_at.clear()
        self.known = known
        self.unknown.clear()

    # -- TwinStateManager -> OccupancyEstimator (SDD Table 8, every step)

    def step_update(self, run_id: str, scenario_id: str, buffer: StepBuffer, settings_version: int,
                    contiguous: bool, fresh_for: timedelta) -> StepUpdate | None:
        """The Room state at the end of a step and its Card Read Events, for the OccupancyEstimator.
        A Room Quantity older than ``fresh_for`` (a silent Sensor, UR-DA-07) is left out; the
        estimator then carries the last value and marks the estimate low confidence."""
        from app.twin.floor_state import RoomSample, StepUpdate
        now = buffer.clock_at
        if now is None:
            return None
        rooms = []
        for room_id, room in sorted(self.rooms.items()):
            quantities = {q: v for q, v in room.quantities.items()
                          if room.quantity_at.get(q) is not None and now - room.quantity_at[q] <= fresh_for}

            def on(kind: str) -> bool:
                a = self.actuators.get(f"{room_id}.{kind}")
                return a is not None and a.operating_state == "on"

            rooms.append(RoomSample(room_id, quantities, on("ac"), on("vent"), on("purifier"),
                                    room.window_state == "open"))
        reads = tuple({"message_id": r["message_id"], "simulated_at": r["simulated_at"], "role": r["role"],
                       "pseudonym": r["pseudonym"]} for r in buffer.rows["card_read_events"])
        return StepUpdate(run_id, scenario_id, buffer.step, now, tuple(rooms), reads, settings_version,
                          contiguous=contiguous)

    def _is_known(self, kind: str, value: str) -> bool:
        if self.known is None or value in self.known[kind]:
            return True
        if value not in self.unknown:
            self.unknown.add(value)
            log.warning("twin: unknown %s %r in the floor data; its values are dropped", kind, value)
        return False

    def _room(self, room_id: str) -> RoomState:
        return self.rooms.setdefault(room_id, RoomState())

    def add(self, buffer: StepBuffer, msg: FloorMessage) -> bool:
        """Add one data message to the buffer of its step; False if it is a repeat."""
        if msg.message_id in buffer.message_ids:
            return False
        buffer.message_ids.add(msg.message_id)
        base = {"run_id": msg.run_id, "message_id": msg.message_id, "step": msg.step,
                "simulated_at": msg.simulated_at}
        rows = buffer.rows
        if msg.room_id is not None and not self._is_known("rooms", msg.room_id):
            return True
        if msg.kind == "telemetry":
            room = self._room(msg.room_id)
            samples = [s for s in msg.samples if self._is_known("sensors", s.sensor_id)]
            reasons = [implausible(s.quantity, s.value) for s in samples]
            # A Sensor that reports an impossible value is faulty in that step, so its other
            # quantities are not trusted either: a glitch sends -40 C together with 0 %RH, and
            # 0 %RH alone is within range (docs/contracts/control-interpretations.md, item 8).
            faulty = {s.sensor_id for s, reason in zip(samples, reasons) if reason}
            for s, reason in zip(samples, reasons):
                if reason is None and s.sensor_id in faulty:
                    reason = SENSOR_FAULT
                rows["telemetry"].append({**base, "sensor_id": s.sensor_id, "quantity": s.quantity,
                                          "value": s.value, "valid": reason is None, "rejected_reason": reason})
                self.sensor_at[s.sensor_id] = msg.simulated_at      # a silent Sensor sends nothing at all
                if reason is None:
                    room.quantities[s.quantity] = s.value
                    room.quantity_at[s.quantity] = msg.simulated_at
        elif msg.kind == "actuators":
            for r in msg.reports:
                if not self._is_known("actuators", r.actuator_id):
                    continue
                rows["actuator_states"].append({**base, "actuator_id": r.actuator_id, "state": r.operating_state,
                                                "setpoint_c": r.setpoint_c, "last_command_id": r.last_command_id})
                rows["energy_readings"].append({**base, "actuator_id": r.actuator_id, "energy_wh": r.energy_wh})
                self.actuators[r.actuator_id] = ActuatorStatus(r.operating_state, r.setpoint_c, r.last_command_id)
                self.sensor_at[f"{msg.room_id}.meter"] = msg.simulated_at     # the energy meter (UR-DA-07)
            self._window(rows, base, msg.room_id, msg.window_state, msg.simulated_at)
        elif msg.kind == "window":
            self._window(rows, base, msg.room_id, msg.window_state, msg.simulated_at)
        elif msg.kind == "card":
            # attributed_room_id is filled in by the OccupancyEstimator (UR-OC-05/06, SDD 2.4)
            rows["card_read_events"].append({**base, "role": msg.role, "pseudonym": msg.pseudonym,
                                             "attributed_room_id": None})
        return True

    def _window(self, rows, base, room_id, state, at) -> None:
        """Store a Window State only when it changes: the 5 s repeats (UR-WN-01) keep
        its Data Age in memory and would otherwise add 108 rows per step."""
        room = self._room(room_id)
        self.sensor_at[f"{room_id}.window"] = at           # the window contact Sensor (UR-DA-07)
        changed = room.window_state != state
        if room.window_at is None or at >= room.window_at:
            if room.window_state != state:
                room.window_changed_at = at
            room.window_state, room.window_at = state, at
        if changed and not any(r["room_id"] == room_id and r["simulated_at"] == at for r in rows["window_states"]):
            rows["window_states"].append({**base, "room_id": room_id, "state": state})
