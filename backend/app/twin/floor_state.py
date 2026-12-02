"""What the StepSynchronizer hands the OccupancyEstimator after every step (SDD Table 8).

In the SDD the TwinStateManager sends the OccupancyEstimator the Room state,
the Card Read Events, the Timetable, the Attendance Rate, the capacities and
the Office Assignment every Simulation Step. ``StepUpdate`` is that message:
small and picklable, so it crosses into the estimator process without a
database round trip (the round trip and the full 60-horizon forecast were
what made an estimate 3-11 steps old, against the 60 s of UR-OC-01).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass(frozen=True)
class RoomSample:
    """The Room at the end of a step: Room Quantities still fresh (UR-DA-07: a value older
    than 180 s is not the present), the Operating States and the Window State."""

    room_id: str
    quantities: dict[str, float]        # quantity -> value; a stale or rejected quantity is absent
    ac_on: bool
    vent_on: bool
    purifier_on: bool
    window_open: bool


@dataclass(frozen=True)
class StepUpdate:
    run_id: str
    scenario_id: str
    step: int
    simulated_at: datetime              # end of the step (the clock)
    rooms: tuple[RoomSample, ...]
    card_reads: tuple[dict[str, Any], ...] = ()    # message_id, simulated_at, role, pseudonym of this step
    settings_version: int = 0           # bumped when the Operator's inputs were reloaded
    forecast: bool | None = None        # None: the estimator decides (every N steps)
    contiguous: bool = True             # False after a restart or a skipped step: backfill first


@dataclass
class EstimateResult:
    """What the estimator returns to the lockstep: per Room its state and flags."""

    step: int
    states: dict[str, str] = field(default_factory=dict)            # room -> occupied | unoccupied
    headcounts: dict[str, int] = field(default_factory=dict)
    co2_headcounts: dict[str, int] = field(default_factory=dict)    # Classrooms In Session only
    low_confidence: set[str] = field(default_factory=set)
    capacity_exceeded: set[str] = field(default_factory=set)
