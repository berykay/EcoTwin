"""Request body of ``POST /api/session`` (UR-CN-05)."""

from __future__ import annotations

from pydantic import BaseModel, Field


class SessionRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(default="", max_length=128)
