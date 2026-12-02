"""Rows produced by the digital twin itself: estimates, commands, alerts, metrics."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Float,
    ForeignKey,
    Identity,
    Index,
    Integer,
    PrimaryKeyConstraint,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base
from app.models.ingest import ACTUATOR_STATES

OCCUPANCY_STATES = ("occupied", "unoccupied")
COMMAND_SOURCES = ("twin", "override", "schedule")
FORECAST_MINUTES = 60
ALERT_KINDS = ("comfort", "co2", "pm25", "window", "sensor", "anomaly", "connection")
ALERT_SEVERITIES = ("info", "warning", "critical")
METRIC_PERIODS = ("day", "week")
METRIC_SOURCES = ("twin", "evaluation_log")


def _in(values: tuple[str, ...]) -> str:
    return ", ".join(repr(v) for v in values)


class OccupancyEstimate(Base):
    """Current headcount and the 60 min forecast of one room at one step (UR-OC-01, UR-OC-09).

    ``forecast_headcounts[i]`` is the predicted headcount ``i + 1`` minutes after
    ``made_at``; one row per (room, step) keeps the table at telemetry scale.
    ``co2_headcount`` is the CO2 mass-balance Headcount of a Classroom In Session
    (UR-OC-07), NULL for other Rooms and outside classes. ``low_confidence`` is set
    when the CO2 reading was stale or rejected or the window was open (SDD 2.4,
    use case V 3B).
    """

    __tablename__ = "occupancy_estimates"
    __table_args__ = (
        UniqueConstraint("run_id", "room_id", "made_at", name="uq_occupancy_estimates_sample"),
        CheckConstraint(f"state IN ({_in(OCCUPANCY_STATES)})", name="state"),
        CheckConstraint("headcount >= 0", name="non_negative"),
        CheckConstraint("co2_headcount IS NULL OR co2_headcount >= 0", name="co2_headcount_non_negative"),
        CheckConstraint(f"cardinality(forecast_headcounts) = {FORECAST_MINUTES}", name="forecast_length"),
        Index("ix_occupancy_estimates_room_made", "room_id", "made_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), nullable=False)
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id"), nullable=False)
    step: Mapped[int] = mapped_column(Integer, nullable=False)
    headcount: Mapped[int] = mapped_column(Integer, nullable=False)
    state: Mapped[str] = mapped_column(Text, nullable=False)
    forecast_headcounts: Mapped[list[int]] = mapped_column(ARRAY(Integer), nullable=False)
    co2_headcount: Mapped[int | None] = mapped_column(Integer, nullable=True)
    low_confidence: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    made_at: Mapped[datetime] = mapped_column(nullable=False)


class Command(Base):
    """A command published to an actuator (IF-05, UR-SM-06, UR-RC-01).

    ``reason`` is the Recommendation attached to the command; ``seq`` is a
    monotonic number so ``GET /api/recommendations?since=`` can page on it.
    ``confirmed_at`` is set when a later IF-02 message echoes the command id.
    The ``(actuator_id, published_at)`` index serves the 10 min spacing check
    for air conditioners (UR-CN-06).
    """

    __tablename__ = "commands"
    __table_args__ = (
        UniqueConstraint("run_id", "message_id", name="uq_commands_message"),
        CheckConstraint(f"source IN ({_in(COMMAND_SOURCES)})", name="source"),
        CheckConstraint(f"state IS NULL OR state IN ({_in(ACTUATOR_STATES)})", name="state"),
        CheckConstraint("state IS NOT NULL OR setpoint_c IS NOT NULL", name="has_payload"),
        CheckConstraint("step >= 0", name="step"),
        Index("ix_commands_actuator_published", "actuator_id", "published_at"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)  # command_id, uuid4 string
    seq: Mapped[int] = mapped_column(BigInteger, Identity(), nullable=False, unique=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), nullable=False)
    message_id: Mapped[str] = mapped_column(String(64), nullable=False)
    step: Mapped[int] = mapped_column(Integer, nullable=False)
    actuator_id: Mapped[str] = mapped_column(ForeignKey("actuators.id"), nullable=False)
    state: Mapped[str | None] = mapped_column(Text)
    setpoint_c: Mapped[float | None] = mapped_column(Float)
    source: Mapped[str] = mapped_column(Text, nullable=False)
    reason: Mapped[str | None] = mapped_column(Text)
    reason_code: Mapped[str | None] = mapped_column(Text)      # translatable Recommendation (UR-CN-08)
    published_at: Mapped[datetime] = mapped_column(nullable=False)
    confirmed_at: Mapped[datetime | None] = mapped_column()


class Override(Base):
    """A time-boxed user override of an actuator (UR-RC-03..05).

    Opened by ``user_id`` at ``starts_at``. It ends at ``ends_at``: by itself when the time
    is up, or earlier when someone cancels it, which pulls ``ends_at`` back to that moment
    and records the canceller in ``ended_by`` (also when it is cancelled the very moment it
    was made: ``ends_at == starts_at``). The row is never deleted: it is the record.
    """

    __tablename__ = "overrides"
    __table_args__ = (
        CheckConstraint(f"state IS NULL OR state IN ({_in(ACTUATOR_STATES)})", name="state"),
        CheckConstraint("state IS NOT NULL OR setpoint_c IS NOT NULL", name="has_payload"),
        CheckConstraint("starts_at <= ends_at", name="interval"),
        Index("ix_overrides_actuator_ends", "actuator_id", "ends_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), nullable=False)
    actuator_id: Mapped[str] = mapped_column(ForeignKey("actuators.id"), nullable=False)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    state: Mapped[str | None] = mapped_column(Text)
    setpoint_c: Mapped[float | None] = mapped_column(Float)
    starts_at: Mapped[datetime] = mapped_column(nullable=False)
    ends_at: Mapped[datetime] = mapped_column(nullable=False)
    ended_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"))


class Alert(Base):
    """A condition needing attention (UR-AL-*, UR-DA-07, UR-PM-07).

    Exactly which thing the alert is about depends on ``kind``: room alerts
    (comfort, co2, pm25, window) set ``room_id``; sensor alerts set
    ``sensor_id``; anomaly alerts set ``actuator_id``. At least one is required.
    """

    __tablename__ = "alerts"
    __table_args__ = (
        CheckConstraint(f"kind IN ({_in(ALERT_KINDS)})", name="kind"),
        CheckConstraint(f"severity IN ({_in(ALERT_SEVERITIES)})", name="severity"),
        CheckConstraint(
            "kind = 'connection' OR room_id IS NOT NULL OR sensor_id IS NOT NULL OR actuator_id IS NOT NULL",
            name="target",
        ),
        Index("ix_alerts_run_raised", "run_id", "raised_at"),
        Index("ix_alerts_open", "run_id", postgresql_where="cleared_at IS NULL"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), nullable=False)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(Text, nullable=False, default="warning")
    room_id: Mapped[str | None] = mapped_column(ForeignKey("rooms.id"))
    sensor_id: Mapped[str | None] = mapped_column(ForeignKey("sensors.id"))
    actuator_id: Mapped[str | None] = mapped_column(ForeignKey("actuators.id"))
    message: Mapped[str | None] = mapped_column(Text)
    raised_at: Mapped[datetime] = mapped_column(nullable=False)
    cleared_at: Mapped[datetime | None] = mapped_column()


class RunMetric(Base):
    """Per-room figures per simulated day or week (UR-PM-01..03).

    Daily rows carry ``energy_kwh``; weekly rows carry the two compliance
    ratios (0..1) and ``occupied_minutes``, the number of Occupied Minutes the
    ratios were computed over. ``source`` says who counted: ``twin`` is what
    ReportingEvaluation computes during the run from EcoTwin's own data (energy
    at 24:00 of each Simulated Day, compliance over the twin's own Occupancy
    State, UR-PM-01..03); ``evaluation_log`` is recomputed after the run from
    the Simulator's Evaluation Log over the Ground-Truth Occupied Minutes (IF-12,
    SDD 3.1), which the run comparison uses. A Room with no Occupied Minutes has
    no compliance ratio (UR-UX-06). ``period_start`` is 00:00 simulated time of
    the day or week.
    """

    __tablename__ = "run_metrics"
    __table_args__ = (
        PrimaryKeyConstraint("run_id", "room_id", "period_kind", "period_start", "source"),
        CheckConstraint(f"period_kind IN ({_in(METRIC_PERIODS)})", name="period_kind"),
        CheckConstraint(f"source IN ({_in(METRIC_SOURCES)})", name="source"),
        CheckConstraint("occupied_minutes IS NULL OR occupied_minutes >= 0", name="occupied_minutes"),
        CheckConstraint(
            "comfort_compliance IS NULL OR comfort_compliance BETWEEN 0 AND 1",
            name="comfort_range",
        ),
        CheckConstraint(
            "air_quality_compliance IS NULL OR air_quality_compliance BETWEEN 0 AND 1",
            name="air_quality_range",
        ),
    )

    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), nullable=False)
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id"), nullable=False)
    period_kind: Mapped[str] = mapped_column(Text, nullable=False)
    period_start: Mapped[datetime] = mapped_column(nullable=False)
    source: Mapped[str] = mapped_column(Text, nullable=False, default="twin", server_default="twin")
    energy_kwh: Mapped[float | None] = mapped_column(Float)
    occupied_minutes: Mapped[int | None] = mapped_column(Integer)
    comfort_compliance: Mapped[float | None] = mapped_column(Float)
    air_quality_compliance: Mapped[float | None] = mapped_column(Float)
