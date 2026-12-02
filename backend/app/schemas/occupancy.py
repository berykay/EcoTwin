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
    co2_headcount: int | None = None             # CO2 mass balance, Classroom In Session (UR-OC-07)
    low_confidence: bool = False


class OccupancyResponse(BaseModel):
    run_id: str
    rooms: list[RoomOccupancy]
    # Card Read Events of the day up to the newest estimate (use case IV): the readers log entries
    # only, so this is an upper bound of the people in the building, not a Headcount.
    building_entries_today: int | None = None
