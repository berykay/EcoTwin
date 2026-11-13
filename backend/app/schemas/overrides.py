"""Body of ``POST /api/overrides`` (UR-RC-03..05)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator


class OverrideRequest(BaseModel):
    actuator_id: str = Field(min_length=3, max_length=64, pattern=r"^[a-z0-9-]+\.(ac|vent|purifier)$")
    operating_state: Literal["on", "standby"] | None = None
    # Any value is accepted and limited to the Setpoint Range 18-26 C (UR-CT-08).
    setpoint_c: float | None = Field(default=None, ge=-50, le=100)

    @model_validator(mode="after")
    def changes_something(self):
        if self.operating_state is None and self.setpoint_c is None:
            raise ValueError("operating_state or setpoint_c is required")
        return self
