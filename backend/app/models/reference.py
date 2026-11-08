"""Static reference data: the floor, its devices, users and operator settings."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, CheckConstraint, Float, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

ROOM_KINDS = ("head", "office", "classroom")
SENSOR_KINDS = ("temperature", "air_quality", "window", "energy")   # no lighting: Won't Have (URD)
ACTUATOR_KINDS = ("ac", "purifier", "ventilation")
USER_ROLES = ("operator", "occupant", "viewer")
CONTROL_MODES = ("manual", "rule_based", "predictive")


def _in(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{v}'" for v in values)


class Room(Base):
    """One room of the Computer Engineering floor (URD 2.6.1)."""

    __tablename__ = "rooms"
    __table_args__ = (CheckConstraint(f"kind IN ({_in(ROOM_KINDS)})", name="kind"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    name_tr: Mapped[str] = mapped_column(Text, nullable=False)
    name_en: Mapped[str] = mapped_column(Text, nullable=False)
    width_m: Mapped[float] = mapped_column(Float, nullable=False)
    depth_m: Mapped[float] = mapped_column(Float, nullable=False)
    height_m: Mapped[float] = mapped_column(Float, nullable=False)
    capacity: Mapped[int] = mapped_column(Integer, nullable=False)


class Sensor(Base):
    """A simulated sensor; each telemetry row references one (UR-DA-07/08)."""

    __tablename__ = "sensors"
    __table_args__ = (CheckConstraint(f"kind IN ({_in(SENSOR_KINDS)})", name="kind"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id"), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(Text, nullable=False)


class Actuator(Base):
    """A controllable device with a rated power (UR-SM-04)."""

    __tablename__ = "actuators"
    __table_args__ = (CheckConstraint(f"kind IN ({_in(ACTUATOR_KINDS)})", name="kind"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id"), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    rated_power_w: Mapped[float] = mapped_column(Float, nullable=False)


class User(Base):
    """Dashboard user (UR-CN-05). An occupant is bound to one room (UR-RC-03)."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(f"role IN ({_in(USER_ROLES)})", name="role"),
        CheckConstraint("role <> 'occupant' OR room_id IS NOT NULL", name="occupant_room"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    role: Mapped[str] = mapped_column(Text, nullable=False)
    room_id: Mapped[str | None] = mapped_column(ForeignKey("rooms.id"))
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)


class Settings(Base):
    """Single-row floor-wide operator settings (UR-CT-09, UR-RC-03).

    ``id`` is constrained to 1 so the table can never hold more than one row.
    Each run copies these and ``room_settings`` into ``runs.settings_snapshot``.
    """

    __tablename__ = "settings"
    __table_args__ = (
        CheckConstraint("id = 1", name="single_row"),
        CheckConstraint(f"control_mode IN ({_in(CONTROL_MODES)})", name="control_mode"),
        CheckConstraint("override_minutes > 0", name="override_minutes"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    control_mode: Mapped[str] = mapped_column(Text, nullable=False, default="rule_based")
    override_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=60)
    updated_at: Mapped[datetime] = mapped_column(nullable=False)
    updated_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"))


class RoomSettings(Base):
    """Comfort Band and air-quality limits per room (UR-CT-10, SDD GET /api/settings)."""

    __tablename__ = "room_settings"
    __table_args__ = (
        CheckConstraint("comfort_min_c < comfort_max_c", name="comfort_band"),
        CheckConstraint("co2_limit_ppm > 0 AND pm25_limit_ugm3 > 0", name="limits_positive"),
    )

    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id"), primary_key=True)
    comfort_min_c: Mapped[float] = mapped_column(Float, nullable=False, default=20.0)
    comfort_max_c: Mapped[float] = mapped_column(Float, nullable=False, default=24.0)
    co2_limit_ppm: Mapped[float] = mapped_column(Float, nullable=False, default=1000.0)
    pm25_limit_ugm3: Mapped[float] = mapped_column(Float, nullable=False, default=15.0)
    updated_at: Mapped[datetime] = mapped_column(nullable=False)
    updated_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"))


class SettingsChange(Base):
    """Audit trail of who changed the settings and what changed (UR-CN-05)."""

    __tablename__ = "settings_changes"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    changed_at: Mapped[datetime] = mapped_column(nullable=False)
    before: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    after: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
