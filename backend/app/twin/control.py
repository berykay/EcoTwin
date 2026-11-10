"""ControlManager (first rule) and CommandDispatcher (SDD 3.1, 3.4, 5.3).

Only the ventilation rule is implemented so far: on when the CO2 concentration
of an Occupied Room exceeds 900 ppm (UR-CT-04), Standby when it has been below
700 ppm for 10 min (UR-CT-05). It proves the path decision -> Command ->
confirmation; the other rules and the checks of SDD 2.4 follow.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from app.twin import messages
from app.twin.ingest import ActuatorStatus, RoomState

log = logging.getLogger(__name__)

CO2_VENT_ON_PPM = 900.0
CO2_VENT_OFF_PPM = 700.0
LOW_CO2_HOLD = timedelta(minutes=10)
MAX_SENDS = 5          # a Command still unconfirmed after this many steps is given up


@dataclass(frozen=True)
class Decision:
    actuator_id: str
    operating_state: str
    setpoint_c: float | None
    reason: str
    source: str = "twin"


class ControlManager:
    def __init__(self) -> None:
        self._low_co2_since: dict[str, datetime] = {}

    def reset(self) -> None:
        self._low_co2_since.clear()

    def decide(self, rooms: dict[str, RoomState], actuators: dict[str, ActuatorStatus],
               occupancy: dict[str, str], now: datetime) -> list[Decision]:
        """Decisions for this step; occupancy maps room_id -> occupied/unoccupied (missing while warming up)."""
        decisions = []
        for room_id, room in sorted(rooms.items()):
            vent = actuators.get(f"{room_id}.vent")
            co2 = room.quantities.get("co2_ppm")
            if vent is None or co2 is None:
                continue
            if co2 < CO2_VENT_OFF_PPM:
                self._low_co2_since.setdefault(room_id, now)
            else:
                self._low_co2_since.pop(room_id, None)
            # Without an estimate yet (first 30 min of a run) a CO2 rise counts as occupancy.
            occupied = occupancy.get(room_id, "occupied") == "occupied"
            if co2 > CO2_VENT_ON_PPM and occupied and vent.operating_state != "on":
                decisions.append(Decision(f"{room_id}.vent", "on", None,
                                          f"CO2 {co2:.0f} ppm above {CO2_VENT_ON_PPM:.0f} ppm in an occupied room"))
            elif (vent.operating_state == "on" and room_id in self._low_co2_since
                  and now - self._low_co2_since[room_id] >= LOW_CO2_HOLD):
                decisions.append(Decision(f"{room_id}.vent", "standby", None,
                                          f"CO2 below {CO2_VENT_OFF_PPM:.0f} ppm for 10 min"))
        return decisions


@dataclass
class Pending:
    command_id: str
    actuator_id: str
    operating_state: str
    setpoint_c: float | None
    source: str
    reason: str
    sends: int = 0


class CommandDispatcher:
    """Sends the Command set of a step and follows each Command until IF-02 confirms it."""

    def __init__(self) -> None:
        self.pending: dict[str, Pending] = {}
        self._counter = 0
        self._session = uuid.uuid4().hex[:6]

    def reset(self) -> None:
        """Start a run. The message ids get a new session part, so that after a backend
        restart in the middle of a run they never repeat ids the simulator has seen
        (it drops a repeated (run_id, message_id) as a QoS 1 duplicate)."""
        self.pending.clear()
        self._counter = 0
        self._session = uuid.uuid4().hex[:6]

    def forget(self, command_ids: list[str]) -> None:
        self.pending = {a: p for a, p in self.pending.items() if p.command_id not in command_ids}

    def confirm(self, actuators: dict[str, ActuatorStatus]) -> list[str]:
        """Command ids that the latest IF-02 reports as applied; they stop being pending."""
        done = [p.command_id for a, p in self.pending.items()
                if a in actuators and actuators[a].last_command_id == p.command_id]
        self.pending = {a: p for a, p in self.pending.items() if p.command_id not in done}
        return done

    def close_step(self, run_id: str, step: int, issued_at: datetime,
                   decisions: list[Decision]) -> tuple[list[tuple[str, dict]], list[dict[str, Any]]]:
        """(topic, body) of every Command of step k and the rows of the new ones.

        A new decision for an Actuator replaces its pending Command; an
        unconfirmed Command is sent again with the same command_id (SDD 5.3).
        """
        new_rows = []
        for d in decisions:
            current = self.pending.get(d.actuator_id)
            if current and (current.operating_state, current.setpoint_c) == (d.operating_state, d.setpoint_c):
                continue
            command_id = str(uuid.uuid4())
            self.pending[d.actuator_id] = Pending(command_id, d.actuator_id, d.operating_state, d.setpoint_c,
                                                  d.source, d.reason)
            new_rows.append({"command_id": command_id, "actuator_id": d.actuator_id, "state": d.operating_state,
                             "setpoint_c": d.setpoint_c, "source": d.source, "reason": d.reason})
        out, rows = [], []
        for actuator_id, p in list(self.pending.items()):
            if p.sends >= MAX_SENDS:
                log.warning("Command %s for %s never confirmed; given up", p.command_id, actuator_id)
                del self.pending[actuator_id]
                continue
            p.sends += 1
            self._counter += 1
            message_id = f"c-{self._session}-{self._counter:07d}"
            out.append((messages.command_topic(run_id, actuator_id),
                        messages.command(run_id, message_id, p.command_id, step, actuator_id, p.operating_state,
                                         p.setpoint_c, p.source, issued_at)))
        for r in new_rows:
            body = next(b for _, b in out if b["command_id"] == r["command_id"])
            rows.append({"id": r["command_id"], "run_id": run_id, "message_id": body["message_id"], "step": step,
                         "actuator_id": r["actuator_id"], "state": r["state"], "setpoint_c": r["setpoint_c"],
                         "source": r["source"], "reason": r["reason"], "published_at": issued_at})
        return out, rows
