"""Database side of the twin: one transaction per step, run records and commands."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

from sqlalchemy import func, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import (
    Actuator,
    Alert,
    ActuatorState,
    CardReadEvent,
    Command,
    EnergyReading,
    Override,
    Room,
    RoomSettings,
    Run,
    RunMetric,
    RunRequest,
    Scenario,
    Sensor,
    Settings,
    SettingsChange,
    Telemetry,
    TimetableEntry,
    User,
    WindowState,
)
from app.twin import scenario as scenario_files
from app.twin.control import ControlInputs, ControlSettings, RoomLimits
from app.twin.ingest import StepBuffer

ROOM_KIND_ORDER = {"head": 0, "office": 1, "classroom": 2}


class UnknownRoom(KeyError):
    """Settings for a Room the floor does not have (yet: Rooms come with the first scenario)."""


def floor_order(room_id: str) -> tuple[int, int, str]:
    """head-office, office-1..N, classroom-1..N: the order of the floor plan."""
    kind = scenario_files.room_kind(room_id)
    number = room_id.rsplit("-", 1)[-1]
    return ROOM_KIND_ORDER[kind], int(number) if number.isdigit() else 0, room_id


TABLES = {"telemetry": Telemetry, "actuator_states": ActuatorState, "energy_readings": EnergyReading,
          "window_states": WindowState, "card_read_events": CardReadEvent}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _upsert(session: Session, model, rows: list[dict]) -> None:
    """INSERT ... ON CONFLICT DO NOTHING as one executemany on the Core table.

    A cached statement with "insertmanyvalues" batching; building a multi-row
    VALUES clause per step instead costs about 0.25 s of CPU per step.
    """
    if rows:
        session.execute(insert(model.__table__).on_conflict_do_nothing(), rows)


class TwinStore:
    def __init__(self, session_factory: Callable[[], Session] | None = None):
        if session_factory is None:
            from app.db import SessionLocal
            session_factory = SessionLocal
        self._session = session_factory

    # -- floor data

    def write_step(self, buffer: StepBuffer, confirmed: list[str], confirmed_at: datetime | None) -> None:
        """All rows of one step and the Commands it confirms, in one transaction.

        The commit does not wait for the disk flush (synchronous_commit off, this transaction
        only): a database crash can lose the last fraction of a second of floor data but never
        corrupts it, and the lockstep saves several milliseconds per step (UR-PF-05).
        """
        with self._session() as s:
            s.execute(text("SET LOCAL synchronous_commit = off"))
            for table, rows in buffer.rows.items():
                if rows:
                    _upsert(s, TABLES[table], rows)
            if confirmed:
                s.execute(update(Command).where(Command.id.in_(confirmed), Command.confirmed_at.is_(None))
                          .values(confirmed_at=confirmed_at))
            s.commit()

    def alert_changes(self, raised: list[dict[str, Any]], cleared: list[int], at: datetime) -> list[int]:
        """Insert raised Alerts (returns their ids) and set cleared_at of cleared ones."""
        ids: list[int] = []
        if not raised and not cleared:
            return ids
        with self._session() as s:
            for row in raised:
                ids.append(s.execute(insert(Alert).values(row).returning(Alert.id)).scalar_one())
            if cleared:
                s.execute(update(Alert).where(Alert.id.in_(cleared), Alert.cleared_at.is_(None))
                          .values(cleared_at=at))
            s.commit()
        return ids

    def restore_state(self, run_id: str) -> tuple[list[tuple], dict[str, tuple[str, datetime]]]:
        """Open Alerts and, per air conditioner, its newest state and last change (start of the step)."""
        with self._session() as s:
            alerts = [(r.id, r.kind, r.room_id, r.sensor_id, r.actuator_id, r.message) for r in s.execute(
                select(Alert).where(Alert.run_id == run_id, Alert.cleared_at.is_(None))).scalars()]
            rows = s.execute(text(
                """SELECT actuator_id, state, simulated_at,
                          lag(state) OVER (PARTITION BY actuator_id ORDER BY step) AS previous
                   FROM actuator_states WHERE run_id = :r AND actuator_id LIKE '%.ac'
                     AND step >= (SELECT coalesce(max(step), 0) - 30 FROM actuator_states WHERE run_id = :r)
                   ORDER BY actuator_id, step"""), {"r": run_id})
            changes: dict[str, tuple[str, datetime | None]] = {}
            for r in rows:
                changed = changes.get(r.actuator_id, (None, None))[1]
                if r.previous is not None and r.previous != r.state:
                    changed = r.simulated_at - timedelta(seconds=60)
                changes[r.actuator_id] = (r.state, changed)
        return alerts, changes

    def control_inputs(self, scenario_id: str) -> ControlInputs:
        """Settings, Timetable, weather and Office Assignment the ControlManager reads (defaults
        where none are stored)."""
        with self._session() as s:
            settings = s.get(Settings, 1)
            limits = {r.room_id: RoomLimits(r.comfort_min_c, r.comfort_max_c, r.co2_limit_ppm, r.pm25_limit_ugm3)
                      for r in s.execute(select(RoomSettings)).scalars()}
            timetable = [(r.room_id, r.starts_at, r.ends_at) for r in s.execute(
                select(TimetableEntry).where(TimetableEntry.scenario_id == scenario_id)
                .order_by(TimetableEntry.starts_at)).scalars()]
            weather_rows = (s.execute(select(Scenario.weather_profile).where(Scenario.id == scenario_id))
                            .scalar() or {}).get("rows", [])
            config = s.execute(select(Scenario.config).where(Scenario.id == scenario_id)).scalar() or {}
        weather = []
        for row in weather_rows:
            try:
                weather.append((datetime.fromisoformat(row["time"]), float(row["outdoor_temperature_c"])))
            except (KeyError, TypeError, ValueError):
                continue
        control = ControlSettings(settings.control_mode, settings.override_minutes, limits) if settings             else ControlSettings(rooms=limits)
        offices = {str(p): str(r) for p, r in (config.get("office_assignment") or {}).items()}
        return ControlInputs(control, timetable, sorted(weather), offices=offices)

    # -- settings (UR-CT-09, UR-CT-10, UR-RC-03)

    @staticmethod
    def _settings(s: Session) -> dict[str, Any]:
        row = s.get(Settings, 1)
        stored = {r.room_id: r for r in s.execute(select(RoomSettings)).scalars()}
        defaults = RoomLimits()
        rooms = []
        for room_id in sorted(s.execute(select(Room.id)).scalars(), key=floor_order):
            r = stored.get(room_id) or defaults
            rooms.append({"room_id": room_id, "comfort_min_c": r.comfort_min_c, "comfort_max_c": r.comfort_max_c,
                          "co2_limit_ppm": r.co2_limit_ppm, "pm25_limit_ugm3": r.pm25_limit_ugm3})
        return {"control_mode": row.control_mode if row else ControlSettings.control_mode,
                "override_minutes": row.override_minutes if row else ControlSettings.override_minutes,
                "rooms": rooms}

    def settings(self) -> dict[str, Any]:
        """The Operator's settings, with the URD defaults for anything not stored yet."""
        with self._session() as s:
            return self._settings(s)

    def save_settings(self, body: dict[str, Any], user: dict[str, Any]) -> dict[str, Any]:
        """Store new settings and who changed what (settings_changes, UR-CN-05)."""
        now = _now()
        with self._session() as s:
            before = self._settings(s)
            known = {r["room_id"] for r in before["rooms"]}
            unknown = sorted(r["room_id"] for r in body["rooms"] if r["room_id"] not in known)
            if unknown:
                raise UnknownRoom(", ".join(unknown))
            _upsert(s, User, [user])
            values = {"control_mode": body["control_mode"], "override_minutes": body["override_minutes"],
                      "updated_at": now, "updated_by": user["id"]}
            s.execute(insert(Settings).values(id=1, **values)
                      .on_conflict_do_update(index_elements=[Settings.id], set_=values))
            for room in body["rooms"]:
                limits = {k: room[k] for k in ("comfort_min_c", "comfort_max_c", "co2_limit_ppm", "pm25_limit_ugm3")}
                limits.update(updated_at=now, updated_by=user["id"])
                s.execute(insert(RoomSettings).values(room_id=room["room_id"], **limits)
                          .on_conflict_do_update(index_elements=[RoomSettings.room_id], set_=limits))
            s.flush()
            after = self._settings(s)
            s.add(SettingsChange(user_id=user["id"], changed_at=now, before=before, after=after))
            s.commit()
        return after

    def add_commands(self, rows: list[dict[str, Any]]) -> None:
        if not rows:
            return
        with self._session() as s:
            s.execute(insert(Command).values(rows).on_conflict_do_nothing())
            s.commit()

    # -- overrides (UR-RC-03..05)

    def add_override(self, run_id: str, actuator_id: str, user: dict[str, Any], state: str | None,
                     setpoint_c: float | None, starts_at: datetime, ends_at: datetime) -> int:
        with self._session() as s:
            _upsert(s, User, [user])
            override_id = s.execute(insert(Override).values(
                run_id=run_id, actuator_id=actuator_id, user_id=user["id"], state=state, setpoint_c=setpoint_c,
                starts_at=starts_at, ends_at=ends_at).returning(Override.id)).scalar_one()
            s.commit()
        return override_id

    def override(self, override_id: int) -> dict[str, Any] | None:
        with self._session() as s:
            row = s.get(Override, override_id)
            return _override_dict(row) if row else None

    def end_override(self, override_id: int, at: datetime, user: dict[str, Any]) -> None:
        """Cancel an override at Simulated Time ``at``; ``user`` is who did it.

        The row stays (UR-RC-05): ``ends_at`` is pulled back to ``at`` (never before ``starts_at``,
        so an override cancelled the moment it was made has no length) and ``ended_by`` is set.
        One that already ended, by time or by a cancellation, is left as it was.
        """
        with self._session() as s:
            row = s.get(Override, override_id)
            if row is None or row.ended_by is not None or at >= row.ends_at:
                return
            _upsert(s, User, [user])
            row.ends_at = max(at, row.starts_at)
            row.ended_by = user["id"]
            s.commit()

    def overrides(self, run_id: str, limit: int = 50) -> list[dict[str, Any]]:
        """Overrides of a run, newest first, with the first Command each one caused."""
        with self._session() as s:
            rows = s.execute(text(
                """SELECT o.id, o.run_id, o.actuator_id, o.user_id, o.state, o.setpoint_c, o.starts_at, o.ends_at,
                          o.ended_by, c.id AS command_id, c.confirmed_at
                   FROM overrides o
                   LEFT JOIN LATERAL (
                       SELECT id, confirmed_at FROM commands c
                       WHERE c.run_id = o.run_id AND c.actuator_id = o.actuator_id AND c.source = 'override'
                         AND c.published_at >= o.starts_at AND c.published_at < o.ends_at
                       ORDER BY c.seq LIMIT 1) c ON true
                   WHERE o.run_id = :r ORDER BY o.starts_at DESC, o.id DESC LIMIT :n"""),
                {"r": run_id, "n": limit}).mappings().all()
        return [dict(r) for r in rows]

    def open_overrides(self, run_id: str) -> list[dict[str, Any]]:
        """Overrides still running at the newest step of the run (restored after a restart)."""
        with self._session() as s:
            latest = s.execute(select(func.max(ActuatorState.simulated_at))
                               .where(ActuatorState.run_id == run_id)).scalar()
            query = select(Override).where(Override.run_id == run_id, Override.ended_by.is_(None))   # not cancelled
            if latest is not None:
                query = query.where(Override.ends_at > latest)
            return [_override_dict(r) for r in s.execute(query.order_by(Override.starts_at)).scalars()]

    # -- scenarios and runs

    def ensure_scenario(self, scenario_id: str, data_dir: Path) -> scenario_files.ScenarioFiles:
        """Load the IF-07 files of a scenario and its Rooms into the tables (idempotent)."""
        files = scenario_files.load(scenario_id, data_dir)
        rooms, sensors, actuators = scenario_files.reference_rows(files.config["room_capacity"])
        config = {"attendance_rate": files.config.get("attendance_rate"),
                  "office_assignment": files.config.get("office_assignment") or {},
                  "start": files.start.isoformat(), "days": files.config.get("days")}
        with self._session() as s:
            _upsert(s, Room, rooms)
            _upsert(s, Sensor, sensors)
            _upsert(s, Actuator, actuators)
            _upsert(s, Scenario, [{"id": files.scenario_id, "seed": files.seed, "config": config,
                                   "weather_profile": {"rows": files.weather}, "created_at": _now()}])
            if s.execute(select(TimetableEntry.id).where(TimetableEntry.scenario_id == files.scenario_id)
                         .limit(1)).first() is None:
                _upsert(s, TimetableEntry, [{"scenario_id": files.scenario_id, "course": f"class-{i + 1}", **t}
                                            for i, t in enumerate(files.timetable)])
            s.commit()
        return files

    def create_run(self, run_id: str, request_id: str, scenario: scenario_files.ScenarioFiles,
                   run_type: str, speed_up: int) -> None:
        now = _now()
        with self._session() as s:
            # The settings the run starts with; the comparison judges comfort against them.
            s.add(Run(id=run_id, scenario_id=scenario.scenario_id, seed=scenario.seed, mode=run_type,
                      state="requested", speed_up=speed_up, settings_snapshot=self._settings(s), requested_at=now))
            s.flush()
            s.add(RunRequest(id=request_id, run_id=run_id, action="start", requested_at=now))
            s.commit()

    def add_request(self, request_id: str, run_id: str, action: str) -> None:
        with self._session() as s:
            s.add(RunRequest(id=request_id, run_id=run_id, action=action, requested_at=_now()))
            s.commit()

    def apply_status(self, run_id: str, request_id: str | None, state: str, reason: str | None) -> str | None:
        """Record an IF-06 status; returns the run's new state, or None for an unknown run."""
        now = _now()
        with self._session() as s:
            run = s.get(Run, run_id)
            if run is None:
                return None
            if request_id is not None:
                s.execute(update(RunRequest).where(RunRequest.id == request_id)
                          .values(status=state, reason=reason, answered_at=now))
            if state == "running" and run.state == "requested":
                run.state, run.started_at = "running", now
            elif state in ("finished", "failed") or (state == "rejected" and run.state == "requested"):
                run.state, run.ended_at = state, now
            elif state == "rejected" and reason == "unknown_run" and run.state == "running":
                # The simulator restarted and lost the run: close it, or it blocks every new one.
                run.state, run.ended_at = "failed", now
            if state == "paused":
                run.paused = True
            elif state == "running" and reason == "resumed":
                run.paused = False
            if run.state in ("finished", "failed", "rejected"):
                run.paused = False
            s.commit()
            return run.state

    def reference_ids(self) -> dict[str, set[str]]:
        """Room, sensor and actuator ids the floor data may use (foreign keys of the ingest tables)."""
        with self._session() as s:
            return {"rooms": set(s.execute(select(Room.id)).scalars()),
                    "sensors": set(s.execute(select(Sensor.id)).scalars()),
                    "actuators": set(s.execute(select(Actuator.id)).scalars())}

    def set_paused(self, run_id: str, paused: bool) -> None:
        """Remember that the Simulator holds (or no longer holds) the run between two steps."""
        with self._session() as s:
            s.execute(update(Run).where(Run.id == run_id).values(paused=paused))
            s.commit()

    def is_paused(self, run_id: str) -> bool:
        with self._session() as s:
            return bool(s.execute(select(Run.paused).where(Run.id == run_id)).scalar())

    def active_run(self, mode: str | None = "twin") -> tuple[str, str] | None:
        """(run_id, scenario_id) of the newest requested or running run of ``mode``
        (the Twin Run by default; None for a run of any kind, IF-06 allows one at a time)."""
        with self._session() as s:
            stmt = select(Run.id, Run.scenario_id).where(Run.state.in_(("requested", "running")))
            if mode is not None:
                stmt = stmt.where(Run.mode == mode)
            row = s.execute(stmt.order_by(Run.requested_at.desc()).limit(1)).first()
            return (row.id, row.scenario_id) if row else None

    def run(self, run_id: str) -> dict[str, Any] | None:
        with self._session() as s:
            run = s.get(Run, run_id)
            return _run_dict(run) if run else None

    def seen_steps(self, run_id: str) -> set[int]:
        """Steps of a run that EcoTwin received sensor readings for (the (run_id, step) index)."""
        with self._session() as s:
            return set(s.execute(select(Telemetry.step).where(Telemetry.run_id == run_id).distinct()).scalars())

    # -- run metrics (ReportingEvaluation, UR-PM-01..03)

    def daily_energy(self, run_id: str, day_start: datetime, day_end: datetime) -> dict[str, float]:
        """kWh of every Room's devices over [day_start, day_end); a step counts for the day it starts
        in, so a reading stamped at the end of a step belongs to the minute before it (UR-UX-05)."""
        with self._session() as s:
            rows = s.execute(text(
                """SELECT a.room_id, sum(e.energy_wh) AS wh
                   FROM energy_readings e JOIN actuators a ON a.id = e.actuator_id
                   WHERE e.run_id = :r AND e.simulated_at - interval '60 seconds' >= :start
                         AND e.simulated_at - interval '60 seconds' < :end
                   GROUP BY a.room_id"""), {"r": run_id, "start": day_start, "end": day_end})
            return {r.room_id: float(r.wh or 0.0) / 1000.0 for r in rows}

    def weekly_compliance(self, run_id: str, week_start: datetime, week_end: datetime,
                          limits: dict[str, RoomLimits]) -> dict[str, tuple[int, float | None, float | None]]:
        """Per Room: (Occupied Minutes, comfort compliance, air quality compliance) over the twin's
        own Occupancy State in [week_start, week_end). A minute is Occupied when the newest
        occupancy estimate at or before it says so; its temperature, CO2 and PM2.5 are the valid
        samples of that step (SDD 2.4; UR-PM-02, UR-PM-03)."""
        out: dict[str, tuple[int, float | None, float | None]] = {}
        with self._session() as s:
            rows = s.execute(text(
                """WITH minute AS (
                       SELECT se.room_id, t.step, t.simulated_at,
                              max(CASE WHEN t.quantity = 'temperature_c' THEN t.value END) AS temp,
                              max(CASE WHEN t.quantity = 'co2_ppm' THEN t.value END) AS co2,
                              max(CASE WHEN t.quantity = 'pm25_ugm3' THEN t.value END) AS pm
                       FROM telemetry t JOIN sensors se ON se.id = t.sensor_id
                       WHERE t.run_id = :r AND t.valid
                             AND t.simulated_at - interval '60 seconds' >= :start
                             AND t.simulated_at - interval '60 seconds' < :end
                       GROUP BY se.room_id, t.step, t.simulated_at)
                   SELECT m.room_id, m.temp, m.co2, m.pm
                   FROM minute m
                   JOIN LATERAL (SELECT o.state FROM occupancy_estimates o
                                 WHERE o.run_id = :r AND o.room_id = m.room_id AND o.made_at <= m.simulated_at
                                 ORDER BY o.made_at DESC LIMIT 1) o ON true
                   WHERE o.state = 'occupied'"""), {"r": run_id, "start": week_start, "end": week_end})
            counts: dict[str, list[int]] = {}
            for r in rows:
                lim = limits.get(r.room_id, RoomLimits())
                c = counts.setdefault(r.room_id, [0, 0, 0])
                c[0] += 1
                if r.temp is not None:
                    c[1] += lim.comfort_min_c <= r.temp <= lim.comfort_max_c
                if r.co2 is not None and r.pm is not None:
                    c[2] += r.co2 < lim.co2_limit_ppm and r.pm < lim.pm25_limit_ugm3
            room_ids = list(s.execute(select(Room.id)).scalars())
        for room_id in room_ids:
            occ, comfort, air = counts.get(room_id, [0, 0, 0])
            out[room_id] = (occ, round(comfort / occ, 4) if occ else None, round(air / occ, 4) if occ else None)
        return out

    def write_metrics(self, rows: list[dict[str, Any]]) -> None:
        """Upsert run_metrics rows (one per run, Room, period and source)."""
        if not rows:
            return
        with self._session() as s:
            stmt = insert(RunMetric).values(rows)
            s.execute(stmt.on_conflict_do_update(
                index_elements=["run_id", "room_id", "period_kind", "period_start", "source"],
                set_={c: getattr(stmt.excluded, c) for c in
                      ("energy_kwh", "occupied_minutes", "comfort_compliance", "air_quality_compliance")}))
            s.commit()

    def metrics(self, run_id: str) -> list[dict[str, Any]]:
        """Every run_metrics row of a run, days then weeks, oldest first."""
        with self._session() as s:
            rows = s.execute(select(RunMetric).where(RunMetric.run_id == run_id)
                             .order_by(RunMetric.period_kind, RunMetric.period_start, RunMetric.room_id,
                                       RunMetric.source)).scalars()
            return [{"room_id": m.room_id, "period_kind": m.period_kind, "period_start": m.period_start.isoformat(),
                     "source": m.source, "energy_kwh": m.energy_kwh, "occupied_minutes": m.occupied_minutes,
                     "comfort_compliance": m.comfort_compliance, "air_quality_compliance": m.air_quality_compliance}
                    for m in rows]

    def run_limits(self, run_id: str) -> dict[str, RoomLimits]:
        """Per-room limits the run started with (settings_snapshot), else the current ones."""
        with self._session() as s:
            run = s.get(Run, run_id)
            rooms = ((run.settings_snapshot or {}).get("rooms") if run else None) or self._settings(s)["rooms"]
        return {r["room_id"]: RoomLimits(r["comfort_min_c"], r["comfort_max_c"], r["co2_limit_ppm"], r["pm25_limit_ugm3"])
                for r in rooms}

    def runs(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._session() as s:
            return [_run_dict(r) for r in s.execute(select(Run).order_by(Run.requested_at.desc()).limit(limit))
                    .scalars()]


def _override_dict(row: Override) -> dict[str, Any]:
    return {"id": row.id, "run_id": row.run_id, "actuator_id": row.actuator_id, "user_id": row.user_id,
            "state": row.state, "setpoint_c": row.setpoint_c, "starts_at": row.starts_at, "ends_at": row.ends_at, "ended_by": row.ended_by}


def _run_dict(run: Run) -> dict[str, Any]:
    return {"run_id": run.id, "scenario_id": run.scenario_id, "run_type": run.mode, "state": run.state,
            "speed_up": run.speed_up, "requested_at": run.requested_at, "started_at": run.started_at,
            "ended_at": run.ended_at}
