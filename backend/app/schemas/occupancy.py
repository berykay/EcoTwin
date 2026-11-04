"""Response bodies of ``GET /api/occupancy``."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class RoomOccupancy(BaseModel):
    room_id: str
    step: int
    made_at: datetime
    headcount: int = Field(ge=0)
    state: str                                   # "occupied" | "unoccupied"
    forecast_headcounts: list[int]               # 60 values, i -> i + 1 minutes after made_at
    low_confidence: bool = False


class OccupancyResponse(BaseModel):
    run_id: str
    rooms: list[RoomOccupancy]
