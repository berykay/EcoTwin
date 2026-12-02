"""ReportingEvaluation (SDD Table 6): the figures of a run, kept in ``run_metrics``.

Two moments, both from SDD Table 8 (TwinStateManager -> ReportingEvaluation,
"24:00 Simulated Time, after a run"):

- During a Twin Run, at 24:00 of every Simulated Day, the energy of each Room
  for that day (UR-PM-01); at the end of every Simulated Week, and at the end
  of the run for the week it stops in, the Comfort and Air Quality Compliance
  of each Room over its Occupied Minutes (UR-PM-02, UR-PM-03). These use what
  EcoTwin itself recorded: its Telemetry Samples and its own Occupancy State
  (URD: an Occupied Minute is one in which the Room is Occupied), ``source =
  'twin'``.
- After a run, from the Simulator's Evaluation Log (IF-12): the same figures
  over the Ground-Truth Occupied Minutes, ``source = 'evaluation_log'``. This
  is what the comparison of a Twin Run with a Baseline Run uses (SDD 3.1), and
  the only way a Baseline Run, during which EcoTwin is disconnected, gets
  figures at all.

The StepSynchronizer calls ``step_closed`` after it has acknowledged a step and
``run_ended`` when the run's status says it is over, so the figures never delay
a step; the store does the sums in SQL.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any, Protocol

from app.twin.compare import EvaluationLog
from app.twin.control import RoomLimits
from app.twin.views import FLOOR_TZ

log = logging.getLogger(__name__)


class MetricsStore(Protocol):
    def daily_energy(self, run_id: str, day_start: datetime, day_end: datetime) -> dict[str, float]: ...
    def weekly_compliance(self, run_id: str, week_start: datetime, week_end: datetime,
                          limits: dict[str, RoomLimits]) -> dict[str, tuple[int, float | None, float | None]]: ...
    def write_metrics(self, rows: list[dict[str, Any]]) -> None: ...


def day_start(at: datetime) -> datetime:
    """00:00 of the Simulated Day of ``at`` on the floor's clock."""
    local = at.astimezone(FLOOR_TZ)
    return local.replace(hour=0, minute=0, second=0, microsecond=0)


def week_start(at: datetime) -> datetime:
    """00:00 of the Monday of the Simulated Week of ``at``."""
    day = day_start(at)
    return day - timedelta(days=day.weekday())


def metric_row(run_id: str, room_id: str, kind: str, start: datetime, source: str, **values) -> dict[str, Any]:
    return {"run_id": run_id, "room_id": room_id, "period_kind": kind, "period_start": start, "source": source,
            "energy_kwh": values.get("energy_kwh"), "occupied_minutes": values.get("occupied_minutes"),
            "comfort_compliance": values.get("comfort_compliance"),
            "air_quality_compliance": values.get("air_quality_compliance")}


class ReportingEvaluation:
    def __init__(self, store: MetricsStore):
        self.store = store
        self._day: datetime | None = None        # start of the Simulated Day the run is in
        self._week: datetime | None = None
        self._run_id: str | None = None
        self._limits: dict[str, RoomLimits] = {}

    def reset(self, run_id: str, limits: dict[str, RoomLimits] | None = None) -> None:
        self._run_id, self._day, self._week = run_id, None, None
        self._limits = dict(limits or {})

    def limits(self, limits: dict[str, RoomLimits]) -> None:
        self._limits = dict(limits)

    # -- during the run

    def step_closed(self, run_id: str, at: datetime | None) -> list[dict[str, Any]]:
        """Called after every acknowledged step with the step's Simulated Time (its end).
        Writes the day's energy when a day has ended and the week's compliance when a week
        has; returns the rows written."""
        if at is None:
            return []
        if run_id != self._run_id:
            self.reset(run_id, self._limits)
        day, week = day_start(at - timedelta(seconds=1)), week_start(at - timedelta(seconds=1))
        written: list[dict[str, Any]] = []
        if self._day is not None and day != self._day:
            written += self._close_day(run_id, self._day)
        if self._week is not None and week != self._week:
            written += self._close_week(run_id, self._week)
        self._day, self._week = day, week
        return written

    def run_ended(self, run_id: str) -> list[dict[str, Any]]:
        """The run is over: the day and the week it stopped in get their figures too."""
        if run_id != self._run_id or self._day is None:
            return []
        written = self._close_day(run_id, self._day) + self._close_week(run_id, self._week)
        self._day = self._week = None
        return written

    def _close_day(self, run_id: str, day: datetime) -> list[dict[str, Any]]:
        try:
            energy = self.store.daily_energy(run_id, day, day + timedelta(days=1))
            rows = [metric_row(run_id, room, "day", day, "twin", energy_kwh=round(kwh, 3))
                    for room, kwh in sorted(energy.items())]
            self.store.write_metrics(rows)
            return rows
        except Exception:
            log.exception("reporting: could not write the energy of %s for run %s", day.date(), run_id)
            return []

    def _close_week(self, run_id: str, week: datetime) -> list[dict[str, Any]]:
        try:
            compliance = self.store.weekly_compliance(run_id, week, week + timedelta(days=7), self._limits)
            rows = [metric_row(run_id, room, "week", week, "twin", occupied_minutes=minutes,
                               comfort_compliance=comfort, air_quality_compliance=air)
                    for room, (minutes, comfort, air) in sorted(compliance.items())]
            self.store.write_metrics(rows)
            return rows
        except Exception:
            log.exception("reporting: could not write the compliance of the week of %s for run %s",
                          week.date(), run_id)
            return []

    # -- after the run, from the Evaluation Log (IF-12)

    @staticmethod
    def from_evaluation_log(evaluation: EvaluationLog, limits: dict[str, RoomLimits]) -> list[dict[str, Any]]:
        """Daily energy and weekly compliance of every Room from the Ground-Truth rows of the log."""
        days: dict[tuple[str, datetime], float] = {}
        weeks: dict[tuple[str, datetime], list[int]] = {}      # occupied, comfort, air quality
        for (step, room_id), (simulated_at, temp, co2, pm, headcount, energy_wh) in evaluation.rows.items():
            end = datetime.fromisoformat(simulated_at)
            at = end - timedelta(seconds=1)                     # the minute the step covers
            days[(room_id, day_start(at))] = days.get((room_id, day_start(at)), 0.0) + energy_wh
            counts = weeks.setdefault((room_id, week_start(at)), [0, 0, 0])
            if headcount > 0:
                lim = limits.get(room_id, RoomLimits())
                counts[0] += 1
                counts[1] += lim.comfort_min_c <= temp <= lim.comfort_max_c
                counts[2] += co2 < lim.co2_limit_ppm and pm < lim.pm25_limit_ugm3
        rows = [metric_row(evaluation.run_id, room, "day", day, "evaluation_log", energy_kwh=round(wh / 1000, 3))
                for (room, day), wh in sorted(days.items())]
        rows += [metric_row(evaluation.run_id, room, "week", week, "evaluation_log", occupied_minutes=occ,
                            comfort_compliance=round(comfort / occ, 4) if occ else None,
                            air_quality_compliance=round(air / occ, 4) if occ else None)
                 for (room, week), (occ, comfort, air) in sorted(weeks.items())]
        return rows
