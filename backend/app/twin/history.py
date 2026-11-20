"""History of one Room Quantity with the periods outside its limits (UR-UX-04, use case II).

Pure functions over the samples of one quantity, one per Simulation Step, used by
``GET /api/rooms/{room_id}/history`` (SDD Table 19):

- the periods outside the Comfort Band (temperature) or the air-quality limit
  (CO2, PM2.5), at full resolution;
- the series thinned to at most ``MAX_POINTS`` buckets for a long time frame;
- the intervals in which a device was On or the window Open.

A sample carries the Simulated Time at the end of its step (simulator-v1 §5),
so it stands for the minute ``(at - 1 min, at]``. Periods and intervals use the
same convention: ``from`` is the start of the first minute, ``to`` the end of the
last one. The comparisons match the comparison page (app/twin/compare.py): the
temperature is inside the band when ``min <= value <= max``; CO2 and PM2.5 are
inside while ``value < limit``.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from math import ceil
from typing import Any, Iterable

from app.twin.control import RoomLimits

STEP = timedelta(minutes=1)
MAX_POINTS = 1440                                     # a day at full resolution
BUCKET_MINUTES = (1, 2, 5, 10, 15, 30, 60, 120, 240)  # a week becomes 10-minute buckets
QUANTITIES = ("temperature_c", "relative_humidity_pct", "co2_ppm", "pm25_ugm3")


@dataclass(frozen=True)
class Sample:
    step: int
    at: datetime          # end of the step
    value: float


@dataclass(frozen=True)
class Limits:
    """The band a quantity should stay in; ``low`` is None for an upper limit only."""
    low: float | None
    high: float
    kind: str             # comfort_band, air_quality

    def side(self, value: float) -> str | None:
        """'below', 'above' or None (inside)."""
        if self.kind == "comfort_band":
            if self.low is not None and value < self.low:
                return "below"
            return "above" if value > self.high else None
        return "above" if value >= self.high else None

    def as_dict(self) -> dict[str, Any]:
        return {"kind": self.kind, "low": self.low, "high": self.high}


def limits_for(quantity: str, room: RoomLimits) -> Limits | None:
    """The Comfort Band for the temperature, the air-quality limit for CO2 and PM2.5;
    None for the humidity, which has no limit in the URD."""
    if quantity == "temperature_c":
        return Limits(room.comfort_min_c, room.comfort_max_c, "comfort_band")
    if quantity == "co2_ppm":
        return Limits(None, room.co2_limit_ppm, "air_quality")
    if quantity == "pm25_ugm3":
        return Limits(None, room.pm25_limit_ugm3, "air_quality")
    return None


def outside_periods(samples: list[Sample], limits: Limits | None) -> list[dict[str, Any]]:
    """Maximal runs of consecutive steps on one side of the limits.

    A missing step (no sample, or an implausible one) ends a period: the time
    without data is not counted as outside.
    """
    if limits is None:
        return []
    periods: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    last_step: int | None = None
    for sample in samples:
        side = limits.side(sample.value)
        joins = current is not None and side == current["side"] and last_step == sample.step - 1
        if joins:
            current["to"] = sample.at
            current["minutes"] += 1
            pick = max if side == "above" else min
            current["extreme"] = pick(current["extreme"], sample.value)
        else:
            if current is not None:
                periods.append(current)
            current = None
            if side is not None:
                current = {"from": sample.at - STEP, "to": sample.at, "minutes": 1, "side": side,
                           "extreme": sample.value}
        last_step = sample.step
    if current is not None:
        periods.append(current)
    return periods


def bucket_minutes(frame_minutes: float) -> int:
    """The smallest bucket that keeps a time frame within MAX_POINTS points."""
    need = ceil(frame_minutes / MAX_POINTS)
    return next((b for b in BUCKET_MINUTES if b >= need), BUCKET_MINUTES[-1])


def thin(samples: list[Sample], start: datetime, minutes: int) -> list[dict[str, Any]]:
    """Mean, min and max of the samples in buckets of ``minutes`` that end at
    ``start + k * minutes``; a bucket without samples has no point."""
    if minutes <= 1:
        return [{"simulated_at": s.at, "value": s.value, "min": s.value, "max": s.value} for s in samples]
    width = timedelta(minutes=minutes)
    buckets: dict[int, list[float]] = {}
    for s in samples:
        index = max(0, ceil((s.at - start) / width) - 1)       # (start + i*w, start + (i+1)*w]
        buckets.setdefault(index, []).append(s.value)
    return [{"simulated_at": start + (i + 1) * width, "value": round(sum(v) / len(v), 3),
             "min": min(v), "max": max(v)} for i, v in sorted(buckets.items())]


def on_intervals(reports: Iterable[tuple[int, datetime, str]], on: str = "on") -> list[dict[str, datetime]]:
    """Intervals of consecutive steps whose report is ``on`` (reports ordered by step)."""
    out: list[dict[str, datetime]] = []
    last_step: int | None = None
    for step, at, state in reports:
        if state == on:
            if out and last_step == step - 1 and out[-1]["to"] == at - STEP:
                out[-1]["to"] = at
            else:
                out.append({"from": at - STEP, "to": at})
        last_step = step
    return out


def window_intervals(changes: Iterable[tuple[datetime, str]], start: datetime, end: datetime) -> list[dict[str, datetime]]:
    """Open intervals within [start, end] from the Window State changes (ordered by time)."""
    out: list[dict[str, datetime]] = []
    opened: datetime | None = None
    for at, state in changes:
        if state == "open" and opened is None:
            opened = at
        elif state != "open" and opened is not None:
            if at > start and opened < end:
                out.append({"from": max(opened, start), "to": min(at, end)})
            opened = None
    if opened is not None and opened < end:
        out.append({"from": max(opened, start), "to": end})
    return out
