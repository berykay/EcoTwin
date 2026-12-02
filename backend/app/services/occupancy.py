"""OccupancyEstimator backed by the database (SDD Table 6, Table 8, Figure 18).

In the SDD the OccupancyEstimator receives, every Simulation Step, the Room
state, the Card Read Events, the Timetable, the Attendance Rate, the room
capacities and the Office Assignment from the TwinStateManager, and sends the
Headcount, the Occupancy State and the predicted Headcount for the next 60 min
back to the TwinStateManager and to the ControlManager. The TwinStateManager is
split in the code: the in-memory Room state lives in ``app.twin.ingest`` and the
records in the tables, so

- every step the lockstep hands over a ``StepUpdate`` (``app.twin.floor_state``)
  with the Room state and the Card Read Events; the Scenario inputs (``timetable``,
  ``scenarios.config``, ``rooms``) are read once per run; the tables are read for
  the history only on first sight of a run and after a long gap;
- outputs go to ``occupancy_estimates`` (one row per Room and step, with the CO2
  mass-balance Headcount) and the attribution of each Card Read Event to
  ``card_read_events.attributed_room_id`` (UR-OC-05/06, SDD 2.4 'estimate
  occupancy'); the ControlManager gets the Occupancy State in memory and
  ``GET /api/occupancy`` reads the tables.

The model itself is ``ml.predictor.OccupancyPredictor``: it combines the CO2
trend, the Timetable and the attributed Card Read Events into the Headcount
(the 'combined with' of SDD 2.4), and holds the mass-balance Headcount beside it
(``ml.mass_balance``). This module moves data between the lockstep, the tables
and the predictor.

    repository = OccupancyRepository()                   # SQLAlchemy sessions
    estimator = OccupancyEstimator(repository)           # loads ml/artifacts/occupancy-xgb.json
    estimator.estimate_step("twin-w46-a", "mock-w46", step=541)

``OccupancyLoop`` runs ``estimator.estimate_pending()`` in a background thread
and is started from the FastAPI lifespan.
"""

from __future__ import annotations

import logging
import math
import sys
import threading
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Iterable
from zoneinfo import ZoneInfo

import pandas as pd
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.config import (
    OCCUPANCY_BACKLOG_STEPS,
    OCCUPANCY_FORECAST_EVERY_STEPS,
    OCCUPANCY_HISTORY_MINUTES,
    OCCUPANCY_MODEL_PATH,
    OCCUPANCY_POLL_SECONDS,
    OCCUPANCY_RUN_STATES,
    OCCUPANCY_TIMEZONE,
)
from app.models import (
    ActuatorState,
    Actuator,
    CardReadEvent,
    OccupancyEstimate,
    Room,
    Run,
    Scenario,
    Sensor,
    Telemetry,
    TimetableEntry,
    WindowState,
)
from app.twin.floor_state import EstimateResult, StepUpdate

logger = logging.getLogger(__name__)

# ``ml/`` lives at the repository root next to ``backend/``. The Docker image
# copies it to /app/ml, so it is importable there without this fallback.
REPO_ROOT = Path(__file__).resolve().parents[3]
if (REPO_ROOT / "ml").is_dir() and str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

QUANTITIES = ["temperature_c", "relative_humidity_pct", "co2_ppm", "pm25_ugm3"]
ACTUATOR_FLAGS = {"ac": "ac_on", "ventilation": "vent_on", "purifier": "purifier_on"}
STATE_FLAGS = ["window_open", "ac_on", "vent_on", "purifier_on"]
READING_COLUMNS = ["room_id", "simulated_at"] + QUANTITIES + STATE_FLAGS
TIMETABLE_COLUMNS = ["room_id", "starts_at", "ends_at", "enrolment"]
CARD_READ_COLUMNS = ["simulated_at", "role", "pseudonym"]
FORECAST_MINUTES = 60
MIN_HISTORY_MINUTES = 30          # 15 min of lag features + 15 min for the Occupancy State
CARD_READ_HOURS = 24              # the features use today's reads and those of the next class
CLASS_GRACE = timedelta(minutes=5)   # UR-OC-06: a read this long after a Class Start Time still belongs to it
STALE_AFTER = timedelta(seconds=180)   # UR-DA-07: a CO2 value older than this is not the present
DEFAULT_ATTENDANCE_RATE = 0.8


# --- Assembling predictor inputs from table rows (pure pandas, testable without a DB)


def _to_tz(series: pd.Series, tz: str) -> pd.Series:
    series = pd.to_datetime(series, utc=True)
    return series.dt.tz_convert(ZoneInfo(tz))


def empty_readings() -> pd.DataFrame:
    return pd.DataFrame({c: pd.Series(dtype="object") for c in READING_COLUMNS})


def assemble_readings(
    telemetry: pd.DataFrame,
    actuators: pd.DataFrame,
    windows: pd.DataFrame,
    tz: str = OCCUPANCY_TIMEZONE,
) -> pd.DataFrame:
    """Turn long table rows into the wide ``readings`` frame the predictor expects.

    telemetry: room_id, simulated_at, quantity, value          (one row per sample)
    actuators: room_id, simulated_at, kind, state              (one row per actuator report)
    windows:   room_id, simulated_at, state                    (one row per window message)

    Each Room gets one row per telemetry instant with the four quantities, the
    actuator flags reported at the same instant and the last Window State at or
    before that instant. Missing actuator reports count as off, a Room without
    any window message as closed.

    A quantity missing at an instant (its Sensor silent or its value rejected,
    UR-DA-06/07) carries the Room's last value forward: the Room must keep a
    Headcount while one Sensor is out (UR-OC-01), and the estimate is marked
    low confidence instead (see ``stale_co2``). Only instants before the first
    value of a quantity are dropped.
    """
    if telemetry.empty:
        return empty_readings()
    tele = telemetry.copy()
    tele["simulated_at"] = _to_tz(tele["simulated_at"], tz)
    wide = (tele.pivot_table(index=["room_id", "simulated_at"], columns="quantity",
                             values="value", aggfunc="last")
                .reset_index())
    for q in QUANTITIES:
        if q not in wide.columns:
            wide[q] = float("nan")
    wide = wide[["room_id", "simulated_at"] + QUANTITIES].sort_values(["room_id", "simulated_at"])
    wide[QUANTITIES] = wide.groupby("room_id")[QUANTITIES].ffill()
    wide = wide.dropna(subset=QUANTITIES)

    if not actuators.empty:
        act = actuators.copy()
        act["simulated_at"] = _to_tz(act["simulated_at"], tz)
        act["flag"] = act["kind"].map(ACTUATOR_FLAGS)
        act = act.dropna(subset=["flag"])
        act["on"] = act["state"].eq("on")
        flags = (act.pivot_table(index=["room_id", "simulated_at"], columns="flag",
                                 values="on", aggfunc="max")
                    .reset_index())
        wide = wide.merge(flags, on=["room_id", "simulated_at"], how="left")
    for flag in ACTUATOR_FLAGS.values():
        if flag not in wide.columns:
            wide[flag] = False
        wide[flag] = wide[flag].eq(True)

    wide = wide.sort_values(["simulated_at", "room_id"]).reset_index(drop=True)
    if not windows.empty:
        win = windows.copy()
        win["simulated_at"] = _to_tz(win["simulated_at"], tz)
        win["window_open"] = win["state"].eq("open")
        win = win.sort_values(["simulated_at", "room_id"])[["room_id", "simulated_at", "window_open"]]
        wide = pd.merge_asof(wide, win, on="simulated_at", by="room_id", direction="backward")
    if "window_open" not in wide.columns:
        wide["window_open"] = False
    wide["window_open"] = wide["window_open"].eq(True)
    return wide[READING_COLUMNS].sort_values(["room_id", "simulated_at"]).reset_index(drop=True)


def stale_co2(telemetry: pd.DataFrame, end, max_age: timedelta = STALE_AFTER) -> set[str]:
    """Rooms whose newest valid CO2 sample is older than ``max_age`` at ``end`` (or absent)."""
    if telemetry.empty:
        return set()
    co2 = telemetry[telemetry["quantity"] == "co2_ppm"]
    rooms = set(telemetry["room_id"])
    newest = pd.to_datetime(co2.groupby("room_id")["simulated_at"].max(), utc=True)
    end = pd.Timestamp(end)
    end = end.tz_convert("UTC") if end.tzinfo else end.tz_localize("UTC")
    fresh = {r for r, t in newest.items() if end - t <= max_age}
    return rooms - fresh


def _frame(rows: Iterable[Any], columns: list[str]) -> pd.DataFrame:
    rows = list(rows)
    if not rows:
        return pd.DataFrame({c: pd.Series(dtype="object") for c in columns})
    return pd.DataFrame(rows, columns=columns)


@dataclass
class StepInputs:
    """Everything the predictor needs for one step of one run."""

    run_id: str
    scenario_id: str
    step: int
    readings: pd.DataFrame
    timetable: pd.DataFrame
    card_reads: pd.DataFrame
    office_assignment: dict[str, str] = field(default_factory=dict)
    attendance_rate: float = DEFAULT_ATTENDANCE_RATE      # IF-07, UR-OC-10
    capacity: dict[str, int] = field(default_factory=dict)   # rooms.capacity
    volumes: dict[str, float] = field(default_factory=dict)  # rooms, m3 (mass balance, UR-OC-07)
    stale_co2: set[str] = field(default_factory=set)         # Rooms whose CO2 is silent or rejected

    @property
    def empty(self) -> bool:
        return self.readings.empty

    def aligned(self) -> "StepInputs":
        """Timetable and card reads in the time zone of the readings.

        pandas refuses to merge timestamps whose zones are different objects
        (``+03:00`` vs ``Europe/Istanbul``), and the predictor merges all three.
        """
        if self.empty:
            return self
        tz = self.readings["simulated_at"].dt.tz
        timetable, card_reads = self.timetable.copy(), self.card_reads.copy()
        # Empty frames are converted too: an empty object column would otherwise
        # become a naive datetime inside the predictor and fail the same merge.
        for col in ("starts_at", "ends_at"):
            timetable[col] = pd.to_datetime(timetable[col], utc=True).dt.tz_convert(tz)
        card_reads["simulated_at"] = pd.to_datetime(card_reads["simulated_at"], utc=True).dt.tz_convert(tz)
        return StepInputs(self.run_id, self.scenario_id, self.step, self.readings, timetable, card_reads,
                          self.office_assignment, self.attendance_rate, self.capacity, self.volumes,
                          self.stale_co2)


@dataclass
class ScenarioInputs:
    """The static inputs of a Scenario (IF-07): read once per run, not per step."""

    timetable: pd.DataFrame
    office_assignment: dict[str, str]
    attendance_rate: float
    capacity: dict[str, int]
    volumes: dict[str, float]


# --- Database access --------------------------------------------------------


class OccupancyRepository:
    """Reads the predictor inputs from the tables and writes the estimates back."""

    def __init__(self, session_factory: Callable[[], Session] | None = None,
                 history_minutes: int = OCCUPANCY_HISTORY_MINUTES, tz: str = OCCUPANCY_TIMEZONE):
        if session_factory is None:
            from app.db import SessionLocal
            session_factory = SessionLocal
        self._session = session_factory
        self.history_minutes = history_minutes
        self.tz = tz

    # -- runs and steps

    def active_runs(self) -> list[tuple[str, str]]:
        """(run_id, scenario_id) of every run the estimator should follow."""
        with self._session() as s:
            stmt = select(Run.id, Run.scenario_id).where(Run.state.in_(OCCUPANCY_RUN_STATES)).order_by(Run.requested_at)
            return [(r.id, r.scenario_id) for r in s.execute(stmt)]

    def latest_step(self, run_id: str) -> int | None:
        with self._session() as s:
            return s.execute(select(func.max(Telemetry.step)).where(Telemetry.run_id == run_id)).scalar()

    def last_estimated_step(self, run_id: str) -> int | None:
        with self._session() as s:
            return s.execute(select(func.max(OccupancyEstimate.step)).where(OccupancyEstimate.run_id == run_id)).scalar()

    # -- inputs

    def scenario_inputs(self, scenario_id: str) -> ScenarioInputs:
        """Timetable, Office Assignment, Attendance Rate (IF-07) and the Rooms' capacity and volume."""
        with self._session() as s:
            timetable = _frame(
                s.execute(
                    select(TimetableEntry.room_id, TimetableEntry.starts_at, TimetableEntry.ends_at,
                           TimetableEntry.enrolment)
                    .where(TimetableEntry.scenario_id == scenario_id)
                    .order_by(TimetableEntry.starts_at)
                ),
                TIMETABLE_COLUMNS,
            )
            config = s.execute(select(Scenario.config).where(Scenario.id == scenario_id)).scalar() or {}
            rooms = list(s.execute(select(Room.id, Room.capacity, Room.width_m, Room.depth_m, Room.height_m)))
        for col in ("starts_at", "ends_at"):
            if not timetable.empty:
                timetable[col] = _to_tz(timetable[col], self.tz)
        try:
            rate = float(config.get("attendance_rate", DEFAULT_ATTENDANCE_RATE))
        except (TypeError, ValueError):
            rate = DEFAULT_ATTENDANCE_RATE
        if not 0.0 < rate <= 1.0:
            rate = DEFAULT_ATTENDANCE_RATE
        return ScenarioInputs(
            timetable=timetable,
            office_assignment=dict(config.get("office_assignment") or {}),
            attendance_rate=rate,
            capacity={r.id: int(r.capacity) for r in rooms},
            volumes={r.id: float(r.width_m * r.depth_m * r.height_m) for r in rooms},
        )

    def load_inputs(self, run_id: str, scenario_id: str, step: int) -> StepInputs:
        scenario = self.scenario_inputs(scenario_id)
        with self._session() as s:
            end = s.execute(
                select(func.max(Telemetry.simulated_at)).where(Telemetry.run_id == run_id, Telemetry.step == step)
            ).scalar()
            if end is None:
                return StepInputs(run_id, scenario_id, step, empty_readings(),
                                  scenario.timetable, _frame([], CARD_READ_COLUMNS), scenario.office_assignment,
                                  scenario.attendance_rate, scenario.capacity, scenario.volumes)
            start = end - timedelta(minutes=self.history_minutes)

            telemetry = _frame(
                s.execute(
                    select(Sensor.room_id, Telemetry.simulated_at, Telemetry.quantity, Telemetry.value)
                    .join(Sensor, Sensor.id == Telemetry.sensor_id)
                    .where(Telemetry.run_id == run_id, Telemetry.valid.is_(True),
                           Telemetry.simulated_at > start, Telemetry.simulated_at <= end)
                ),
                ["room_id", "simulated_at", "quantity", "value"],
            )
            actuators = _frame(
                s.execute(
                    select(Actuator.room_id, ActuatorState.simulated_at, Actuator.kind, ActuatorState.state)
                    .join(Actuator, Actuator.id == ActuatorState.actuator_id)
                    .where(ActuatorState.run_id == run_id,
                           ActuatorState.simulated_at > start, ActuatorState.simulated_at <= end)
                ),
                ["room_id", "simulated_at", "kind", "state"],
            )
            # Window messages inside the window plus the last one before it per Room,
            # so a window that opened long ago is still seen as open.
            in_range = select(WindowState.room_id, WindowState.simulated_at, WindowState.state).where(
                WindowState.run_id == run_id, WindowState.simulated_at > start, WindowState.simulated_at <= end)
            before = (select(WindowState.room_id, WindowState.simulated_at, WindowState.state)
                      .where(WindowState.run_id == run_id, WindowState.simulated_at <= start)
                      .distinct(WindowState.room_id)
                      .order_by(WindowState.room_id, WindowState.simulated_at.desc()))
            windows = _frame(list(s.execute(in_range)) + list(s.execute(before)),
                             ["room_id", "simulated_at", "state"])

            card_reads = _frame(
                s.execute(
                    select(CardReadEvent.simulated_at, CardReadEvent.role, CardReadEvent.pseudonym)
                    .where(CardReadEvent.run_id == run_id, CardReadEvent.simulated_at <= end,
                           CardReadEvent.simulated_at > end - timedelta(hours=CARD_READ_HOURS))
                    .order_by(CardReadEvent.simulated_at)
                ),
                CARD_READ_COLUMNS,
            )

        readings = assemble_readings(telemetry, actuators, windows, self.tz)
        stale = stale_co2(telemetry, end)
        if not card_reads.empty:
            card_reads["simulated_at"] = _to_tz(card_reads["simulated_at"], self.tz)
        return StepInputs(run_id, scenario_id, step, readings, scenario.timetable, card_reads,
                          scenario.office_assignment, scenario.attendance_rate, scenario.capacity,
                          scenario.volumes, stale)

    # -- outputs

    def write_estimates(self, run_id: str, step: int, rows: list[dict[str, Any]]) -> int:
        """Insert one ``occupancy_estimates`` row per predictor row; repeats are ignored."""
        if not rows:
            return 0
        values = [
            {
                "run_id": run_id,
                "room_id": r["room_id"],
                "step": step,
                "headcount": int(r["headcount"]),
                "state": r["occupancy_state"],
                "forecast_headcounts": [int(v) for v in r["forecast"]],
                "co2_headcount": None if r.get("co2_headcount") is None else int(r["co2_headcount"]),
                "low_confidence": bool(r.get("low_confidence", False)),
                "made_at": datetime.fromisoformat(r["simulated_at"]),
            }
            for r in rows
        ]
        with self._session() as s:
            result = s.execute(
                insert(OccupancyEstimate).values(values).on_conflict_do_nothing(
                    constraint="uq_occupancy_estimates_sample")
            )
            s.commit()
            return result.rowcount if result.rowcount is not None and result.rowcount >= 0 else len(values)

    def latest_estimates(self, run_id: str) -> list[dict[str, Any]]:
        """The newest estimate of every Room of a run (what the ControlManager and the API read)."""
        with self._session() as s:
            stmt = (select(OccupancyEstimate)
                    .where(OccupancyEstimate.run_id == run_id)
                    .distinct(OccupancyEstimate.room_id)
                    .order_by(OccupancyEstimate.room_id, OccupancyEstimate.made_at.desc()))
            return [
                {
                    "room_id": e.room_id,
                    "step": e.step,
                    "made_at": e.made_at,
                    "headcount": e.headcount,
                    "state": e.state,
                    "forecast_headcounts": list(e.forecast_headcounts),
                    "co2_headcount": e.co2_headcount,
                    "low_confidence": e.low_confidence,
                }
                for e in s.execute(stmt).scalars()
            ]

    def attribute_card_reads(self, run_id: str, attributed: dict[str, str | None]) -> None:
        """Record where the OccupancyEstimator attributed the step's Card Read Events
        ({message_id: room_id}); the flow OccupancyEstimator -> TwinStateManager of SDD Table 8."""
        rows = [(m, r) for m, r in attributed.items() if r is not None]
        if not rows:
            return
        with self._session() as s:
            for message_id, room_id in rows:
                s.execute(update(CardReadEvent).where(CardReadEvent.run_id == run_id,
                                                      CardReadEvent.message_id == message_id)
                          .values(attributed_room_id=room_id))
            s.commit()

    def card_reads_of_day(self, run_id: str, at: datetime) -> list[tuple[Any, str | None, Any]]:
        """(simulated_at, attributed_room_id, message_id) of the day's reads up to ``at``, oldest first."""
        day_start = at.replace(hour=0, minute=0, second=0, microsecond=0)
        with self._session() as s:
            return [(r.simulated_at, r.attributed_room_id, r.message_id) for r in s.execute(
                select(CardReadEvent.simulated_at, CardReadEvent.attributed_room_id, CardReadEvent.message_id)
                .where(CardReadEvent.run_id == run_id, CardReadEvent.simulated_at >= day_start,
                       CardReadEvent.simulated_at <= at).order_by(CardReadEvent.simulated_at))]

    def building_entries(self, run_id: str, at: datetime) -> int:
        """Card Read Events of the run on the day of ``at`` (use case IV: the building-level count;
        entries only, so an upper bound of who is in the building)."""
        day_start = at.replace(hour=0, minute=0, second=0, microsecond=0)
        with self._session() as s:
            return int(s.execute(
                select(func.count()).select_from(CardReadEvent)
                .where(CardReadEvent.run_id == run_id, CardReadEvent.simulated_at >= day_start,
                       CardReadEvent.simulated_at <= at)
            ).scalar() or 0)

    def latest_run(self) -> str | None:
        """The most recently started active run, for ``GET /api/occupancy`` without ``run_id``."""
        with self._session() as s:
            stmt = (select(Run.id).where(Run.state.in_(OCCUPANCY_RUN_STATES))
                    .order_by(Run.started_at.desc().nulls_last(), Run.requested_at.desc()).limit(1))
            return s.execute(stmt).scalar()


# --- Estimator ----------------------------------------------------------------


def load_predictor(model_path: str | None = OCCUPANCY_MODEL_PATH):
    """``OccupancyPredictor`` from ml/; raises if ml or the model artifact is missing."""
    from ml.predictor import OccupancyPredictor

    return OccupancyPredictor(model_path) if model_path else OccupancyPredictor()


class FloorHistory:
    """The readings of one run the estimator keeps in memory, one row per Room and step,
    fed by ``StepUpdate`` messages; the database is read only to backfill after a restart."""

    def __init__(self, history_minutes: int, tz: str):
        self.history_minutes = history_minutes
        self.tz = ZoneInfo(tz)
        self.readings: pd.DataFrame = empty_readings()
        self.card_reads: pd.DataFrame = _frame([], CARD_READ_COLUMNS)
        self.last_step: int | None = None
        self.last_co2_at: dict[str, datetime] = {}
        self.last_forecast: dict[str, tuple[datetime, list[int]]] = {}

    def backfill(self, inputs: StepInputs) -> None:
        self.readings = inputs.readings.copy()
        self.card_reads = inputs.card_reads.copy()
        self.last_step = inputs.step
        if not self.readings.empty:
            fresh_rooms = set(self.readings["room_id"]) - inputs.stale_co2
            newest = self.readings.groupby("room_id")["simulated_at"].max()
            self.last_co2_at = {r: t.to_pydatetime() for r, t in newest.items() if r in fresh_rooms}

    def add(self, update: StepUpdate) -> None:
        at = pd.Timestamp(update.simulated_at)
        at = at.tz_convert(self.tz) if at.tzinfo else at.tz_localize(self.tz)
        rows = []
        for room in update.rooms:
            q = room.quantities
            if "co2_ppm" in q:
                self.last_co2_at[room.room_id] = at.to_pydatetime()
            rows.append({"room_id": room.room_id, "simulated_at": at,
                         **{k: float(q[k]) if k in q else float("nan") for k in QUANTITIES},
                         "window_open": room.window_open, "ac_on": room.ac_on, "vent_on": room.vent_on,
                         "purifier_on": room.purifier_on})
        if rows:
            new = pd.DataFrame(rows, columns=READING_COLUMNS)
            frames = [f for f in (self.readings, new) if not f.empty]
            self.readings = pd.concat(frames, ignore_index=True)
            self.readings = self.readings[self.readings["simulated_at"] > at - timedelta(minutes=self.history_minutes)]
            # a silent or rejected Sensor carries the last value forward (see assemble_readings)
            self.readings = self.readings.sort_values(["room_id", "simulated_at"]).reset_index(drop=True)
            self.readings[QUANTITIES] = self.readings.groupby("room_id")[QUANTITIES].ffill()
            self.readings = self.readings.dropna(subset=QUANTITIES).reset_index(drop=True)
        if update.card_reads:
            new_reads = pd.DataFrame(list(update.card_reads), columns=CARD_READ_COLUMNS)
            new_reads["simulated_at"] = _to_tz(new_reads["simulated_at"], str(self.tz))
            frames = [f for f in (self.card_reads, new_reads) if not f.empty]
            self.card_reads = pd.concat(frames, ignore_index=True)
            self.card_reads = self.card_reads[self.card_reads["simulated_at"] > at - timedelta(hours=CARD_READ_HOURS)]
        self.last_step = update.step

    def stale_rooms(self, now: datetime) -> set[str]:
        rooms = set(self.readings["room_id"]) if not self.readings.empty else set()
        return {r for r in rooms if r not in self.last_co2_at or now - self.last_co2_at[r] > STALE_AFTER}

    def inputs(self, update: StepUpdate, scenario: ScenarioInputs) -> StepInputs:
        now = pd.Timestamp(update.simulated_at)
        now = (now.tz_convert(self.tz) if now.tzinfo else now.tz_localize(self.tz)).to_pydatetime()
        return StepInputs(update.run_id, update.scenario_id, update.step, self.readings, scenario.timetable,
                          self.card_reads, scenario.office_assignment, scenario.attendance_rate,
                          scenario.capacity, scenario.volumes, self.stale_rooms(now))


class CardReadAttribution:
    """Where each Card Read Event goes (SDD 2.4 'estimate occupancy', Table 6).

    A professor's read goes to that professor's Faculty Office (UR-OC-05). A student's
    read goes to the Classroom of the class with the earliest Class Start Time after the
    read on that day (UR-OC-06); when several classes start then, the reads are shared
    between them in proportion to their Expected Headcount (each read to the class
    furthest below its share); when no class follows that day the read counts only in
    the building total (``OccupancyRepository.building_entries``)."""

    def __init__(self, scenario: ScenarioInputs):
        self.scenario = scenario
        self.class_reads: dict[tuple[str, pd.Timestamp], int] = {}

    def _expected(self, enrolment) -> int:
        return max(1, int(math.floor(float(enrolment) * self.scenario.attendance_rate + 0.5)))

    def attribute(self, role: str | None, pseudonym: str | None, at) -> str | None:
        if role == "professor":
            return self.scenario.office_assignment.get(pseudonym or "") or None
        if role != "student" or self.scenario.timetable.empty:
            return None
        at = pd.Timestamp(at)
        tt = self.scenario.timetable
        starts = pd.to_datetime(tt["starts_at"])
        if at.tzinfo is not None and starts.dt.tz is None:
            at = at.tz_localize(None)
        elif at.tzinfo is None and starts.dt.tz is not None:
            at = at.tz_localize(starts.dt.tz)
        same_day = starts.dt.tz_convert(at.tz).dt.date == at.date() if starts.dt.tz is not None else starts.dt.date == at.date()
        upcoming = tt[same_day & (starts + CLASS_GRACE > at)]
        if upcoming.empty:
            return None
        first = pd.to_datetime(upcoming["starts_at"]).min()
        candidates = upcoming[pd.to_datetime(upcoming["starts_at"]) == first]
        shares = sorted(((self.class_reads.get((r.room_id, first), 0) / self._expected(r.enrolment), r.room_id)
                         for r in candidates.itertuples()))
        room = shares[0][1]
        self.class_reads[(room, first)] = self.class_reads.get((room, first), 0) + 1
        return room

    def restore(self, reads: Iterable[tuple[Any, str | None, Any]]) -> None:
        """Rebuild the shares from (simulated_at, attributed_room_id, enrolment-free) rows of the day."""
        for at, room, _ in reads:
            if room is None:
                continue
            at = pd.Timestamp(at)
            tt = self.scenario.timetable
            if tt.empty:
                continue
            starts = pd.to_datetime(tt[tt["room_id"] == room]["starts_at"])
            after = starts[starts + CLASS_GRACE > at]
            if not after.empty:
                first = after.min()
                self.class_reads[(room, first)] = self.class_reads.get((room, first), 0) + 1


def carry_forecast(previous: tuple[datetime, list[int]] | None, now: datetime, headcount: int) -> list[int]:
    """The last 60 min forecast shifted to ``now``: value i is still i + 1 min after ``now``.
    Minutes beyond the old horizon repeat its last value; without a previous forecast the
    current Headcount is held (UR-OC-09 allows a forecast up to 300 s old)."""
    if previous is None:
        return [int(headcount)] * FORECAST_MINUTES
    made_at, values = previous
    shift = max(0, int(round((now - made_at).total_seconds() / 60)))
    tail = values[shift:] if shift < len(values) else []
    pad = tail[-1] if tail else (values[-1] if values else headcount)
    return [int(v) for v in tail] + [int(pad)] * (FORECAST_MINUTES - len(tail))


class OccupancyEstimator:
    """Runs the predictor on one step of a run and stores the result.

    Two ways in: ``estimate_update`` takes the step's floor state from the lockstep
    (SDD Table 8) and keeps the history in memory, so an estimate costs one feature
    pass and one insert; ``estimate_step`` reads the step's history from the tables
    (the seed script and the polling loop). The 60 min forecast (UR-OC-09, Data Age
    <= 300 s) is computed every ``forecast_every`` steps and carried in between; the
    nowcast (UR-OC-01, <= 60 s) every step."""

    def __init__(self, repository: OccupancyRepository, predictor: Any | None = None,
                 backlog_steps: int = OCCUPANCY_BACKLOG_STEPS, forecast_every: int = OCCUPANCY_FORECAST_EVERY_STEPS):
        self.repository = repository
        self.predictor = predictor or load_predictor()
        self.backlog_steps = max(0, backlog_steps)
        self.forecast_every = max(1, forecast_every)
        self._next_step: dict[str, int] = {}
        self._scenarios: dict[str, ScenarioInputs] = {}
        self._history: dict[str, FloorHistory] = {}
        self._attribution: dict[str, CardReadAttribution] = {}
        self._settings_version: dict[str, int] = {}

    # -- shared

    def _scenario(self, scenario_id: str, refresh: bool = False) -> ScenarioInputs:
        if refresh or scenario_id not in self._scenarios:
            self._scenarios[scenario_id] = self.repository.scenario_inputs(scenario_id)
        return self._scenarios[scenario_id]

    def _run(self, inputs: StepInputs, forecast: bool, history: FloorHistory | None) -> list[dict[str, Any]]:
        if inputs.empty:
            logger.debug("occupancy: run %s step %s has no telemetry", inputs.run_id, inputs.step)
            return []
        inputs = inputs.aligned()
        span = inputs.readings.groupby("room_id")["simulated_at"].agg(lambda t: t.max() - t.min())
        if (span < pd.Timedelta(minutes=MIN_HISTORY_MINUTES - 1)).all():
            logger.debug("occupancy: run %s step %s has less than %d min of history", inputs.run_id, inputs.step,
                         MIN_HISTORY_MINUTES)
            return []
        rows = self.predictor.predict(inputs.readings, inputs.timetable, inputs.card_reads,
                                      inputs.office_assignment, attendance_rate=inputs.attendance_rate,
                                      capacity=inputs.capacity, forecast=forecast, stale_co2=inputs.stale_co2,
                                      volumes=inputs.volumes)
        if not rows:
            return []
        for r in rows:
            made_at = datetime.fromisoformat(r["simulated_at"])
            if r.get("forecast") is None:
                previous = history.last_forecast.get(r["room_id"]) if history is not None else None
                r["forecast"] = carry_forecast(previous, made_at, r["headcount"])
            elif history is not None:
                history.last_forecast[r["room_id"]] = (made_at, list(r["forecast"]))
        self.repository.write_estimates(inputs.run_id, inputs.step, rows)
        return rows

    @staticmethod
    def result(step: int, rows: list[dict[str, Any]]) -> EstimateResult:
        out = EstimateResult(step)
        for r in rows:
            out.states[r["room_id"]] = r["occupancy_state"]
            out.headcounts[r["room_id"]] = int(r["headcount"])
            if r.get("co2_headcount") is not None:
                out.co2_headcounts[r["room_id"]] = int(r["co2_headcount"])
            if r.get("low_confidence"):
                out.low_confidence.add(r["room_id"])
            if r.get("capacity_exceeded"):
                out.capacity_exceeded.add(r["room_id"])
        return out

    # -- from the lockstep (TwinService -> OccupancyRunner)

    def estimate_update(self, update: StepUpdate) -> list[dict[str, Any]]:
        """Predict every Room at the step of ``update`` from the in-memory history."""
        history = self._history.get(update.run_id)
        gap = update.step - history.last_step if history is not None and history.last_step is not None else 1
        backfilled = history is None or not update.contiguous or not 0 < gap <= self.backlog_steps + 1
        if backfilled:
            # First sight of the run, a restart or a run that went on without us: the tables
            # hold the past. A gap of a few steps is bridged by the 1 min feature grid.
            history = self._history[update.run_id] = FloorHistory(self.repository.history_minutes, self.repository.tz)
            history.backfill(self.repository.load_inputs(update.run_id, update.scenario_id, update.step))
            for other in [r for r in self._history if r != update.run_id]:
                del self._history[other]            # one Twin Run at a time (IF-06)
        else:
            history.add(update)
        refresh = self._settings_version.get(update.scenario_id) != update.settings_version
        self._settings_version[update.scenario_id] = update.settings_version
        scenario = self._scenario(update.scenario_id, refresh=refresh)
        self._attribute(update, scenario, fresh=backfilled)
        forecast = update.forecast if update.forecast is not None else (
            update.step % self.forecast_every == 0 or not history.last_forecast)
        return self._run(history.inputs(update, scenario), forecast, history)

    def _attribute(self, update: StepUpdate, scenario: ScenarioInputs, fresh: bool) -> None:
        """UR-OC-05/06 for the step's Card Read Events; the shares of the day are rebuilt from the
        tables on first sight of the run (a restart keeps the proportion between classes)."""
        attribution = self._attribution.get(update.run_id)
        if attribution is None or fresh or attribution.scenario is not scenario:
            attribution = self._attribution[update.run_id] = CardReadAttribution(scenario)
            try:
                attribution.restore(self.repository.card_reads_of_day(update.run_id, update.simulated_at))
            except Exception:
                logger.exception("occupancy: could not restore the Card Read shares of run %s", update.run_id)
        if not update.card_reads:
            return
        attributed = {r["message_id"]: attribution.attribute(r.get("role"), r.get("pseudonym"), r["simulated_at"])
                      for r in update.card_reads if r.get("message_id")}
        try:
            self.repository.attribute_card_reads(update.run_id, attributed)
        except Exception:
            logger.exception("occupancy: could not record the Card Read attribution of step %s", update.step)

    # -- from the tables (seed script, OccupancyLoop)

    def estimate_step(self, run_id: str, scenario_id: str, step: int) -> list[dict[str, Any]]:
        """Predict every Room at ``step`` and write the rows; [] when there is no usable input."""
        return self._run(self.repository.load_inputs(run_id, scenario_id, step), True, None)

    def _first_step(self, run_id: str, latest: int) -> int:
        """Newest step for a run seen for the first time; after a restart, the step
        following the last stored estimate unless that is further back than the backlog."""
        last = self.repository.last_estimated_step(run_id)
        if last is None:
            return latest
        return max(last + 1, latest - self.backlog_steps)

    def estimate_pending(self) -> dict[str, int]:
        """Estimate the next pending step of every active run. Returns {run_id: step}.

        A run is followed step by step from the first step seen; when the loop
        falls more than ``backlog_steps`` behind the newest telemetry it skips
        ahead, because the estimate describes the floor now, not its past.
        """
        done: dict[str, int] = {}
        active = self.repository.active_runs()
        for run_id in list(self._next_step):
            if run_id not in {r for r, _ in active}:
                del self._next_step[run_id]
        for run_id, scenario_id in active:
            latest = self.repository.latest_step(run_id)
            if latest is None:
                continue
            step = self._next_step.get(run_id)
            if step is None:
                step = self._first_step(run_id, latest)
            elif latest - step > self.backlog_steps:
                logger.warning("occupancy: run %s is %d steps behind, skipping to step %d",
                               run_id, latest - step, latest)
                step = latest
            if step > latest:
                continue
            try:
                rows = self.estimate_step(run_id, scenario_id, step)
            except Exception:
                logger.exception("occupancy: run %s step %s failed", run_id, step)
                rows = []
            self._next_step[run_id] = step + 1
            if rows:
                done[run_id] = step
        return done


class OccupancyLoop:
    """Background thread calling ``estimate_pending`` until stopped."""

    def __init__(self, estimator: OccupancyEstimator, poll_seconds: float = OCCUPANCY_POLL_SECONDS):
        self.estimator = estimator
        self.poll_seconds = poll_seconds
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread is not None:
            return
        self._thread = threading.Thread(target=self._run, name="occupancy-estimator", daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 5.0) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout)
            self._thread = None

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                done = self.estimator.estimate_pending()
            except Exception:
                logger.exception("occupancy: polling failed")
                done = {}
            # Catch up immediately while there is work; otherwise wait for the next step.
            self._stop.wait(0 if done else self.poll_seconds)


def start_occupancy_loop() -> OccupancyLoop:
    """Build and start the loop for the FastAPI lifespan.

    Raises ``RuntimeError`` (and so aborts startup) when the predictor cannot be
    built: a silently disabled estimator leaves ``/api/occupancy`` empty and the
    frontend shows no predictions. Set ``OCCUPANCY_ENABLED=0`` to run without it.
    """
    try:
        estimator = OccupancyEstimator(OccupancyRepository())
    except Exception as exc:  # missing ml package, missing model artifact, ...
        model_path = OCCUPANCY_MODEL_PATH or "ml/artifacts/occupancy-xgb.json"
        reason = str(exc).splitlines()[0] if str(exc) else type(exc).__name__   # no XGBoost stack trace
        message = (
            f"Occupancy estimator cannot start ({reason}). "
            f"Expected model at {model_path}; the file is versioned in git (git pull), "
            "or retrain with `bash ml/make_dataset.sh 12 && python -m ml.training.train`. "
            "Set OCCUPANCY_ENABLED=0 to start the API without the estimator."
        )
        logger.critical(message)
        raise RuntimeError(message) from exc
    loop = OccupancyLoop(estimator)
    loop.start()
    return loop
