from __future__ import annotations

import json
from datetime import datetime
from math import isfinite
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class Telemetry(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    schema_version: Literal[1]
    scenario_id: Literal["demo-v1"]
    run_id: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9._:-]+$")
    room_id: Literal["demo-room"]
    sequence: int = Field(ge=0)
    simulated_at: datetime
    temperature_c: float
    co2_ppm: float
    ventilation_on: bool
    last_command_id: str | None = Field(max_length=64)

    @model_validator(mode="before")
    @classmethod
    def schema_version_must_be_integer(cls, value):
        if isinstance(value, dict) and type(value.get("schema_version")) is not int:
            raise ValueError("schema_version must be an integer")
        return value

    @field_validator("simulated_at")
    @classmethod
    def timezone_required(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("simulated_at must include a timezone")
        return value

    @field_validator("temperature_c")
    @classmethod
    def valid_temperature(cls, value: float) -> float:
        if not isfinite(value) or not -20 <= value <= 60:
            raise ValueError("temperature_c must be finite and between -20 and 60")
        return value

    @field_validator("co2_ppm")
    @classmethod
    def valid_co2(cls, value: float) -> float:
        if not isfinite(value) or not 350 <= value <= 5000:
            raise ValueError("co2_ppm must be finite and between 350 and 5000")
        return value

    @field_validator("last_command_id")
    @classmethod
    def valid_command_id(cls, value: str | None) -> str | None:
        if value is not None and not value:
            raise ValueError("last_command_id must be null or non-empty")
        return value


def decode_telemetry(payload: bytes) -> Telemetry:
    """Parse the ISO timestamp, then validate all wire fields without coercion."""
    raw = json.loads(payload)
    if not isinstance(raw, dict) or not isinstance(raw.get("simulated_at"), str):
        raise ValueError("simulated_at must be an ISO timestamp string")
    timestamp = raw["simulated_at"]
    if timestamp.endswith("Z"):
        timestamp = timestamp[:-1] + "+00:00"
    raw["simulated_at"] = datetime.fromisoformat(timestamp)
    return Telemetry.model_validate(raw)


class VentilationRequest(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    enabled: bool
