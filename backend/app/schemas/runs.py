"""Request bodies of run control: ``POST /api/runs`` and ``/fast-forward`` (IF-06)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class RunStartRequest(BaseModel):
    scenario_id: str = Field(pattern=r"^[A-Za-z0-9._-]{1,64}$")
    run_type: Literal["twin", "baseline"] = "twin"
    speed_up: int = Field(default=600, ge=1, le=600)


class FastForwardRequest(BaseModel):
    minutes: int = Field(ge=1, le=10080)   # at most a week of simulated minutes
