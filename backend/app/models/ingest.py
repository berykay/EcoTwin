"""Rows written from simulator messages. Every table is scoped by ``run_id``.

Every floor message carries ``step`` and a ``message_id`` unique within the run
(SDD 5.3); a QoS 1 redelivery repeats the pair ``(run_id, message_id)`` and is
rejected by the UNIQUE constraint with ``ON CONFLICT DO NOTHING``.
``simulated_at`` is the simulator's clock; ``received_at`` is PostgreSQL's
clock at insert time and is never taken from the message.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

ACTUATOR_STATES = ("on", "standby")
CARD_ROLES = ("professor", "student")
WINDOW_STATES = ("open", "closed")


class Telemetry(Base):
    """One measured quantity of one sensor at one simulated instant (UR-DA-01, UR-DA-08).

    One IF-01 message holds several samples, so the dedup key is
    ``(run_id, message_id, sensor_id, quantity)``. Implausible samples are kept
    (UR-DA-08) but flagged ``valid = false`` so models skip them (UR-DA-06).
    """

    __tablename__ = "telemetry"
    __table_args__ = (
        UniqueConstraint("run_id", "message_id", "sensor_id", "quantity", name="uq_telemetry_dedup"),
        CheckConstraint("step >= 0", name="step"),
        CheckConstraint("valid OR rejected_reason IS NOT NULL", name="rejected_reason"),
        Index("ix_telemetry_sensor_time", "sensor_id", "simulated_at"),
        Index("ix_telemetry_run_step", "run_id", "step"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), nullable=False)
    message_id: Mapped[str] = mapped_column(String(64), nullable=False)
    step: Mapped[int] = mapped_column(Integer, nullable=False)
    sensor_id: Mapped[str] = mapped_column(ForeignKey("sensors.id"), nullable=False)
    quantity: Mapped[str] = mapped_column(Text, nullable=False)
    value: Mapped[float] = mapped_column(Float, nullable=False)
    simulated_at: Mapped[datetime] = mapped_column(nullable=False)
    received_at: Mapped[datetime] = mapped_column(nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    rejected_reason: Mapped[str | None] = mapped_column(Text)


class ActuatorState(Base):
    """Reported operating state of an actuator from one IF-02 message (UR-DA-02).

    ``last_command_id`` is how the CommandDispatcher confirms a command.
    """

    __tablename__ = "actuator_states"
    __table_args__ = (
        UniqueConstraint("run_id", "message_id", "actuator_id", name="uq_actuator_states_dedup"),
        CheckConstraint(f"state IN ({', '.join(repr(s) for s in ACTUATOR_STATES)})", name="state"),
        CheckConstraint("step >= 0", name="step"),
        Index("ix_actuator_states_actuator_time", "actuator_id", "simulated_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), nullable=False)
    message_id: Mapped[str] = mapped_column(String(64), nullable=False)
    step: Mapped[int] = mapped_column(Integer, nullable=False)
    actuator_id: Mapped[str] = mapped_column(ForeignKey("actuators.id"), nullable=False)
    state: Mapped[str] = mapped_column(Text, nullable=False)
    setpoint_c: Mapped[float | None] = mapped_column(Float)
    last_command_id: Mapped[str | None] = mapped_column(String(64))
    simulated_at: Mapped[datetime] = mapped_column(nullable=False)
    received_at: Mapped[datetime] = mapped_column(nullable=False, server_default=text("CURRENT_TIMESTAMP"))


class EnergyReading(Base):
    """Energy used by an actuator during one step, as IF-02 reports it (UR-DA-03).

    ``energy_wh`` is the interval value, not a running total; daily kWh
    (UR-PM-01, UR-UX-05) is the sum over the steps that start in that day.
    """

    __tablename__ = "energy_readings"
    __table_args__ = (
        UniqueConstraint("run_id", "message_id", "actuator_id", name="uq_energy_readings_dedup"),
        CheckConstraint("energy_wh >= 0", name="non_negative"),
        CheckConstraint("step >= 0", name="step"),
        Index("ix_energy_readings_actuator_time", "actuator_id", "simulated_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), nullable=False)
    message_id: Mapped[str] = mapped_column(String(64), nullable=False)
    step: Mapped[int] = mapped_column(Integer, nullable=False)
    actuator_id: Mapped[str] = mapped_column(ForeignKey("actuators.id"), nullable=False)
    energy_wh: Mapped[float] = mapped_column(Float, nullable=False)
    simulated_at: Mapped[datetime] = mapped_column(nullable=False)
    received_at: Mapped[datetime] = mapped_column(nullable=False, server_default=text("CURRENT_TIMESTAMP"))


class WindowState(Base):
    """Window State of a Room from one IF-03 window message (UR-WN-01).

    The simulator publishes a message on every change and every 5 simulated
    seconds; ``simulated_at`` is the instant of the message, ``step`` the step it
    falls in. The OccupancyEstimator reads the last state at or before each
    minute as its ``window_open`` input.
    """

    __tablename__ = "window_states"
    __table_args__ = (
        UniqueConstraint("run_id", "message_id", name="uq_window_states_dedup"),
        CheckConstraint(f"state IN ({', '.join(repr(s) for s in WINDOW_STATES)})", name="state"),
        CheckConstraint("step >= 0", name="step"),
        Index("ix_window_states_room_time", "room_id", "simulated_at"),
        Index("ix_window_states_run_step", "run_id", "step"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), nullable=False)
    message_id: Mapped[str] = mapped_column(String(64), nullable=False)
    step: Mapped[int] = mapped_column(Integer, nullable=False)
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id"), nullable=False)
    state: Mapped[str] = mapped_column(Text, nullable=False)
    simulated_at: Mapped[datetime] = mapped_column(nullable=False)
    received_at: Mapped[datetime] = mapped_column(nullable=False, server_default=text("CURRENT_TIMESTAMP"))


class CardReadEvent(Base):
    """Entrance badge event: role, pseudonym and simulated time only (UR-CN-03, UR-DA-04).

    ``attributed_room_id`` records where the twin assigned the person
    (UR-OC-05 professor -> own office, UR-OC-06 student -> next class).
    """

    __tablename__ = "card_read_events"
    __table_args__ = (
        UniqueConstraint("run_id", "message_id", name="uq_card_read_events_dedup"),
        CheckConstraint(f"role IN ({', '.join(repr(r) for r in CARD_ROLES)})", name="role"),
        CheckConstraint("step >= 0", name="step"),
        Index("ix_card_read_events_run_time", "run_id", "simulated_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), nullable=False)
    message_id: Mapped[str] = mapped_column(String(64), nullable=False)
    step: Mapped[int] = mapped_column(Integer, nullable=False)
    role: Mapped[str] = mapped_column(Text, nullable=False)
    pseudonym: Mapped[str] = mapped_column(String(128), nullable=False)
    attributed_room_id: Mapped[str | None] = mapped_column(ForeignKey("rooms.id"))
    simulated_at: Mapped[datetime] = mapped_column(nullable=False)
    received_at: Mapped[datetime] = mapped_column(nullable=False, server_default=text("CURRENT_TIMESTAMP"))


class GroundTruthHeadcount(Base):
    """The simulator's real headcount, for evaluation only (UR-OC-02, UR-OC-08).

    Never read by the live API or the control/occupancy models.
    """

    __tablename__ = "ground_truth_headcounts"
    __table_args__ = (
        CheckConstraint("headcount >= 0", name="non_negative"),
        UniqueConstraint("run_id", "room_id", "simulated_at", name="uq_ground_truth_headcounts_sample"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), nullable=False)
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id"), nullable=False)
    headcount: Mapped[int] = mapped_column(Integer, nullable=False)
    simulated_at: Mapped[datetime] = mapped_column(nullable=False)
