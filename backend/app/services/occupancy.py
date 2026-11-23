"""OccupancyEstimator backed by the database (SDD Table 6, Table 8, Figure 18).

In the SDD the OccupancyEstimator receives, every Simulation Step, the Room
state, the Card Read Events, the Timetable and the Office Assignment from the
TwinStateManager, and sends the Headcount, the Occupancy State and the
predicted Headcount for the next 60 min back to the TwinStateManager and to the
ControlManager. Until those two components exist, the database is the
TwinStateManager:

- inputs are read from ``telemetry`` (joined with ``sensors``), ``actuator_states``
  (joined with ``actuators``), ``window_states``, ``card_read_events``,
  ``timetable`` and ``scenarios.config["office_assignment"]``;
- outputs are written to ``occupancy_estimates`` (one row per Room and step),
  where the ControlManager and ``GET /api/occupancy`` read them.

The model itself is ``ml.predictor.OccupancyPredictor``; this module only moves
data between the tables and the predictor.

    repository = OccupancyRepository()                   # SQLAlchemy sessions
    estimator = OccupancyEstimator(repository)           # loads ml/artifacts/occupancy-xgb.json
    estimator.estimate_step("twin-w46-a", "mock-w46", step=541)

``OccupancyLoop`` runs ``estimator.estimate_pending()`` in a background thread
and is started from the FastAPI lifespan.
"""

from __future__ import annotations

import logging
import sys
import threading
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Iterable
from zoneinfo import ZoneInfo

import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.config import (
    OCCUPANCY_BACKLOG_STEPS,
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
    Run,
    Scenario,
    Sensor,
    Telemetry,
    TimetableEntry,
    WindowState,
)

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
    wide = wide[["room_id", "simulated_at"] + QUANTITIES]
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
                          self.office_assignment)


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

    def load_inputs(self, run_id: str, scenario_id: str, step: int) -> StepInputs:
        with self._session() as s:
            end = s.execute(
                select(func.max(Telemetry.simulated_at)).where(Telemetry.run_id == run_id, Telemetry.step == step)
            ).scalar()
            if end is None:
                return StepInputs(run_id, scenario_id, step, empty_readings(),
                                  _frame([], TIMETABLE_COLUMNS), _frame([], CARD_READ_COLUMNS), {})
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

            timetable = _frame(
                s.execute(
                    select(TimetableEntry.room_id, TimetableEntry.starts_at, TimetableEntry.ends_at,
                           TimetableEntry.enrolment)
                    .where(TimetableEntry.scenario_id == scenario_id)
                    .order_by(TimetableEntry.starts_at)
                ),
                TIMETABLE_COLUMNS,
            )
            card_reads = _frame(
                s.execute(
                    select(CardReadEvent.simulated_at, CardReadEvent.role, CardReadEvent.pseudonym)
                    .where(CardReadEvent.run_id == run_id, CardReadEvent.simulated_at <= end)
                    .order_by(CardReadEvent.simulated_at)
                ),
                CARD_READ_COLUMNS,
            )
            config = s.execute(select(Scenario.config).where(Scenario.id == scenario_id)).scalar() or {}

        readings = assemble_readings(telemetry, actuators, windows, self.tz)
        for col in ("starts_at", "ends_at"):
            if not timetable.empty:
                timetable[col] = _to_tz(timetable[col], self.tz)
        if not card_reads.empty:
            card_reads["simulated_at"] = _to_tz(card_reads["simulated_at"], self.tz)
        assignment = dict(config.get("office_assignment") or {})
        return StepInputs(run_id, scenario_id, step, readings, timetable, card_reads, assignment)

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
                    "low_confidence": e.low_confidence,
                }
                for e in s.execute(stmt).scalars()
            ]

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


class OccupancyEstimator:
    """Runs the predictor on one step of a run and stores the result."""

    def __init__(self, repository: OccupancyRepository, predictor: Any | None = None,
                 backlog_steps: int = OCCUPANCY_BACKLOG_STEPS):
        self.repository = repository
        self.predictor = predictor or load_predictor()
        self.backlog_steps = max(0, backlog_steps)
        self._next_step: dict[str, int] = {}

    def estimate_step(self, run_id: str, scenario_id: str, step: int) -> list[dict[str, Any]]:
        """Predict every Room at ``step`` and write the rows; [] when there is no usable input."""
        inputs = self.repository.load_inputs(run_id, scenario_id, step)
        if inputs.empty:
            logger.debug("occupancy: run %s step %s has no telemetry", run_id, step)
            return []
        inputs = inputs.aligned()
        span = inputs.readings.groupby("room_id")["simulated_at"].agg(lambda t: t.max() - t.min())
        if (span < pd.Timedelta(minutes=MIN_HISTORY_MINUTES - 1)).all():
            logger.debug("occupancy: run %s step %s has less than %d min of history", run_id, step,
                         MIN_HISTORY_MINUTES)
            return []
        rows = self.predictor.predict(inputs.readings, inputs.timetable, inputs.card_reads,
                                      inputs.office_assignment)
        if not rows:
            return []
        self.repository.write_estimates(run_id, step, rows)
        return rows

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
