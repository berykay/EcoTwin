"""Scenarios, their timetables, and runs (one twin or baseline execution)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, Boolean, CheckConstraint, ForeignKey, Index, Integer, String, Text, false
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

RUN_MODES = ("twin", "baseline")
RUN_STATES = ("requested", "running", "finished", "rejected", "failed")
RUN_REQUEST_ACTIONS = ("start", "stop")
RUN_REQUEST_STATES = ("pending", "running", "finished", "rejected", "failed")


def _in(values: tuple[str, ...]) -> str:
    return ", ".join(repr(v) for v in values)


class Scenario(Base):
    """The part of a scenario EcoTwin may know (URD 1.3.1, SDD IF-07).

    ``config`` holds only what IF-07 hands to EcoTwin: ``attendance_rate`` and
    ``office_assignment`` (``{pseudonym: room_id}``). The occupancy scenario (who
    arrives when) and the fault scenario belong to the Simulator alone; keeping
    them out of this table is what keeps the occupancy estimate honest
    (UR-OC-02).
    """

    __tablename__ = "scenarios"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    seed: Mapped[int] = mapped_column(BigInteger, nullable=False)
    config: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    weather_profile: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(nullable=False)


class TimetableEntry(Base):
    """A scheduled class or office hour in a scenario (UR-DA-05)."""

    __tablename__ = "timetable"
    __table_args__ = (
        CheckConstraint("starts_at < ends_at", name="interval"),
        Index("ix_timetable_scenario_room_start", "scenario_id", "room_id", "starts_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    scenario_id: Mapped[str] = mapped_column(ForeignKey("scenarios.id"), nullable=False)
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id"), nullable=False)
    course: Mapped[str] = mapped_column(Text, nullable=False)
    starts_at: Mapped[datetime] = mapped_column(nullable=False)
    ends_at: Mapped[datetime] = mapped_column(nullable=False)
    enrolment: Mapped[int] = mapped_column(Integer, nullable=False)


class Run(Base):
    """One execution of a scenario, in twin or baseline mode (UR-CN-04, IF-06).

    ``id`` is the ``run_id`` EcoTwin chooses and every message carries. ``seed``
    is copied from the scenario so an imported Evaluation Log (IF-12) can be
    checked against the run record. ``state`` follows the IF-06 status.
    ``paused`` is true while the Simulator holds the run between two steps
    (IF-06 pause); it is kept here so a restart of the backend does not forget it.
    """

    __tablename__ = "runs"
    __table_args__ = (
        CheckConstraint(f"mode IN ({_in(RUN_MODES)})", name="mode"),
        CheckConstraint(f"state IN ({_in(RUN_STATES)})", name="state"),
        CheckConstraint("speed_up BETWEEN 1 AND 600", name="speed_up"),
    )

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    scenario_id: Mapped[str] = mapped_column(ForeignKey("scenarios.id"), nullable=False, index=True)
    seed: Mapped[int] = mapped_column(BigInteger, nullable=False)
    mode: Mapped[str] = mapped_column(Text, nullable=False)
    state: Mapped[str] = mapped_column(Text, nullable=False, default="requested")
    speed_up: Mapped[int] = mapped_column(Integer, nullable=False)
    paused: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=false())
    settings_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    requested_at: Mapped[datetime] = mapped_column(nullable=False)
    started_at: Mapped[datetime | None] = mapped_column()
    ended_at: Mapped[datetime | None] = mapped_column()


class RunRequest(Base):
    """An IF-06 run-control request and the status the simulator answered (SDD 5.3)."""

    __tablename__ = "run_requests"
    __table_args__ = (
        CheckConstraint(f"action IN ({_in(RUN_REQUEST_ACTIONS)})", name="action"),
        CheckConstraint(f"status IS NULL OR status IN ({_in(RUN_REQUEST_STATES)})", name="status"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)  # request_id
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), nullable=False, index=True)
    action: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str | None] = mapped_column(Text)
    reason: Mapped[str | None] = mapped_column(Text)
    requested_at: Mapped[datetime] = mapped_column(nullable=False)
    answered_at: Mapped[datetime | None] = mapped_column()
