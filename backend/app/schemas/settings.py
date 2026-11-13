"""Body of ``PUT /api/settings`` (UR-CT-09, UR-CT-10, UR-RC-03)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator

# A Comfort Band lies inside the Setpoint Range (UR-CT-08), as the dashboard also checks.
SETPOINT_MIN_C, SETPOINT_MAX_C = 18.0, 26.0


class RoomLimitsBody(BaseModel):
    room_id: str = Field(min_length=1, max_length=64)
    comfort_min_c: float = Field(ge=SETPOINT_MIN_C, le=SETPOINT_MAX_C)
    comfort_max_c: float = Field(ge=SETPOINT_MIN_C, le=SETPOINT_MAX_C)
    co2_limit_ppm: float = Field(gt=400, le=5000)
    pm25_limit_ugm3: float = Field(gt=0, le=500)

    @model_validator(mode="after")
    def band_is_ordered(self):
        if self.comfort_min_c >= self.comfort_max_c:
            raise ValueError("comfort_min_c must be below comfort_max_c")
        return self


class SettingsBody(BaseModel):
    control_mode: Literal["manual", "rule_based", "predictive"]
    override_minutes: int = Field(ge=1, le=1440)
    rooms: list[RoomLimitsBody] = Field(default_factory=list, max_length=64)

    @model_validator(mode="after")
    def rooms_once(self):
        ids = [r.room_id for r in self.rooms]
        if len(ids) != len(set(ids)):
            raise ValueError("a room is listed twice")
        return self
