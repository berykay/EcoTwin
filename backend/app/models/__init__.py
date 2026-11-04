"""Persistence models (kalıcı veri modelleri).

Importing this package registers every table on ``Base.metadata``, which is
what Alembic's ``env.py`` compares against the database for autogenerate.
Add new model modules to the import list below.
"""

from app.models.base import Base
from app.models.ingest import (
    ActuatorState,
    CardReadEvent,
    EnergyReading,
    GroundTruthHeadcount,
    Telemetry,
    WindowState,
)
from app.models.reference import Actuator, Room, RoomSettings, Sensor, Settings, SettingsChange, User
from app.models.scenario import Run, RunRequest, Scenario, TimetableEntry
from app.models.twin import Alert, Command, OccupancyEstimate, Override, RunMetric

__all__ = [
    "Base",
    "Actuator",
    "ActuatorState",
    "Alert",
    "CardReadEvent",
    "Command",
    "EnergyReading",
    "GroundTruthHeadcount",
    "OccupancyEstimate",
    "Override",
    "Room",
    "RoomSettings",
    "Run",
    "RunRequest",
    "RunMetric",
    "Scenario",
    "Sensor",
    "Settings",
    "SettingsChange",
    "Telemetry",
    "TimetableEntry",
    "User",
    "WindowState",
]
