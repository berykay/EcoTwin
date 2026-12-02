"""Read side for the dashboard (IF-09, docs/contracts/dashboard-api.md).

Everything comes from the Alembic tables the twin writes, so the dashboard
shows exactly what EcoTwin knows: sensor readings (never the simulator's true
values), device reports, the newest occupancy estimate and the Commands with
their Recommendations. Times are Simulated Times.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Callable
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.twin import history
from app.twin.alerts import code as alert_code

QUANTITIES = ("temperature_c", "relative_humidity_pct", "co2_ppm", "pm25_ugm3")
DEVICE_KINDS = {"ac": "ac", "ventilation": "vent", "purifier": "purifier"}
STALE_AFTER_S = 60          # UR-DA-01: Room Quantities with a Data Age of at most 60 s
LATEST_WINDOW_STEPS = 10    # how far back the latest reading of a Room is searched


class NoRun(LookupError):
    pass


FLOOR_TZ = ZoneInfo("Europe/Istanbul")    # the floor's time zone; Türkiye has no DST


def _iso(value: datetime | None) -> str | None:
    """Simulated Time in the floor's offset (+03:00), as the simulator writes it."""
    return value.astimezone(FLOOR_TZ).isoformat() if value is not None else None


iso = _iso


def _iso_all(item: dict[str, Any]) -> dict[str, Any]:
    return {k: _iso(v) if isinstance(v, datetime) else v for k, v in item.items()}


class DashboardViews:
    def __init__(self, session_factory: Callable[[], Session] | None = None):
        if session_factory is None:
            from app.db import SessionLocal
            session_factory = SessionLocal
        self._session = session_factory

    # ---------------------------------------------------------------- run

    def resolve_run(self, s: Session, run_id: str | None) -> dict[str, Any]:
        """The requested run, else the newest Twin Run that has data, else the newest Twin Run."""
        if run_id is not None:
            row = s.execute(text("SELECT id, scenario_id, state FROM runs WHERE id = :r"), {"r": run_id}).first()
        else:
            # "Has data" through the (run_id, step) index: an EXISTS here was planned as a scan
            # of the whole telemetry table per run (~1 s with a few weeks of runs, on every poll).
            row = s.execute(text(
                """SELECT r.id, r.scenario_id, r.state FROM runs r
                   WHERE r.mode = 'twin'
                   ORDER BY (SELECT t.step FROM telemetry t WHERE t.run_id = r.id ORDER BY t.step LIMIT 1) IS NOT NULL DESC,
                            r.requested_at DESC LIMIT 1""")).first()
        if row is None:
            raise NoRun(run_id or "no twin run yet")
        return {"run_id": row.id, "scenario_id": row.scenario_id, "state": row.state}

    # ---------------------------------------------------------------- floor

    def floor(self, run_id: str | None = None) -> dict[str, Any]:
        with self._session() as s:
            run = self.resolve_run(s, run_id)
            rid = run["run_id"]
            last = s.execute(text("SELECT max(step) AS step, max(simulated_at) AS at FROM telemetry WHERE run_id = :r"),
                             {"r": rid}).first()
            rooms = {r.id: {"room_id": r.id, "kind": r.kind, "name_tr": r.name_tr, "name_en": r.name_en,
                            "capacity": r.capacity}
                     for r in s.execute(text("SELECT id, kind, name_tr, name_en, capacity FROM rooms ORDER BY id"))}
            for room in rooms.values():
                room.update({"step": None, "simulated_at": None, **{q: None for q in QUANTITIES},
                             "data_age_s": None, "stale": True, "window_state": None,
                             "ac_state": None, "ac_setpoint_c": None, "vent_state": None, "purifier_state": None,
                             "energy_wh": None, "headcount": None, "occupancy_state": None,
                             "occupancy_low_confidence": None, "occupancy_at": None,
                             "co2_headcount": None, "quantity_age_s": {}, "stale_quantities": []})
            if last.step is None:
                return {**run, "step": None, "simulated_at": None, "rooms": list(rooms.values())}
            since = last.step - LATEST_WINDOW_STEPS
            for r in s.execute(text(
                    """SELECT DISTINCT ON (se.room_id, t.quantity) se.room_id, t.quantity, t.value, t.step,
                              t.simulated_at
                       FROM telemetry t JOIN sensors se ON se.id = t.sensor_id
                       WHERE t.run_id = :r AND t.step >= :since AND t.valid
                       ORDER BY se.room_id, t.quantity, t.step DESC"""), {"r": rid, "since": since}):
                room = rooms.get(r.room_id)
                if room is None:
                    continue
                room[r.quantity] = r.value
                room["quantity_age_s"][r.quantity] = (last.at - r.simulated_at).total_seconds()
                if room["simulated_at"] is None or r.simulated_at > datetime.fromisoformat(room["simulated_at"]):
                    room["step"], room["simulated_at"] = r.step, _iso(r.simulated_at)
            for r in s.execute(text(
                    """SELECT DISTINCT ON (a.id) a.room_id, a.kind, st.state, st.setpoint_c, e.energy_wh
                       FROM actuator_states st JOIN actuators a ON a.id = st.actuator_id
                       LEFT JOIN energy_readings e ON e.run_id = st.run_id AND e.message_id = st.message_id
                                                  AND e.actuator_id = st.actuator_id
                       WHERE st.run_id = :r AND st.step >= :since
                       ORDER BY a.id, st.step DESC"""), {"r": rid, "since": since}):
                room = rooms.get(r.room_id)
                if room is None:
                    continue
                prefix = DEVICE_KINDS[r.kind]
                room[f"{prefix}_state"] = r.state
                if prefix == "ac":
                    room["ac_setpoint_c"] = r.setpoint_c
                if r.energy_wh is not None:
                    room["energy_wh"] = (room["energy_wh"] or 0) + r.energy_wh
            for r in s.execute(text(
                    """SELECT DISTINCT ON (room_id) room_id, state FROM window_states
                       WHERE run_id = :r ORDER BY room_id, simulated_at DESC"""), {"r": rid}):
                if r.room_id in rooms:
                    rooms[r.room_id]["window_state"] = r.state
            for r in s.execute(text(
                    """SELECT DISTINCT ON (room_id) room_id, headcount, state, low_confidence, co2_headcount,
                              made_at
                       FROM occupancy_estimates WHERE run_id = :r ORDER BY room_id, made_at DESC"""), {"r": rid}):
                if r.room_id in rooms:
                    rooms[r.room_id].update({"headcount": r.headcount, "occupancy_state": r.state,
                                             "occupancy_low_confidence": r.low_confidence,
                                             "co2_headcount": r.co2_headcount,
                                             "occupancy_at": _iso(r.made_at)})
            for room in rooms.values():
                if room["simulated_at"] is not None:
                    age = (last.at - datetime.fromisoformat(room["simulated_at"])).total_seconds()
                    room["data_age_s"] = age
                    # Data Age is kept per value (SDD Table 6, TwinStateManager): one silent Sensor
                    # makes its own quantities stale, not the Room's newest reading (use case I, 4B).
                    room["stale_quantities"] = sorted(q for q, a in room["quantity_age_s"].items() if a > STALE_AFTER_S)
                    room["stale"] = age > STALE_AFTER_S or bool(room["stale_quantities"])
            return {**run, "step": last.step, "simulated_at": _iso(last.at), "rooms": list(rooms.values())}

    # ---------------------------------------------------------------- history

    def room_history(self, room_id: str, minutes: int = 60, run_id: str | None = None) -> dict[str, Any]:
        """Readings of one Room per step over the last ``minutes`` simulated minutes, oldest first."""
        with self._session() as s:
            run = self.resolve_run(s, run_id)
            rid = run["run_id"]
            if s.execute(text("SELECT 1 FROM rooms WHERE id = :room"), {"room": room_id}).first() is None:
                raise KeyError(room_id)
            last = s.execute(text("SELECT max(step) FROM telemetry WHERE run_id = :r"), {"r": rid}).scalar()
            readings: dict[int, dict[str, Any]] = {}
            if last is None:
                return {**run, "room_id": room_id, "readings": []}
            since = last - minutes + 1
            for r in s.execute(text(
                    """SELECT t.step, t.simulated_at, t.quantity, t.value FROM telemetry t
                       JOIN sensors se ON se.id = t.sensor_id
                       WHERE t.run_id = :r AND se.room_id = :room AND t.step >= :since AND t.valid"""),
                    {"r": rid, "room": room_id, "since": since}):
                row = readings.setdefault(r.step, {"step": r.step, "simulated_at": _iso(r.simulated_at),
                                                   **{q: None for q in QUANTITIES}, "window_state": None,
                                                   "ac_state": None, "ac_setpoint_c": None, "vent_state": None,
                                                   "purifier_state": None, "headcount": None})
                row[r.quantity] = r.value
            for r in s.execute(text(
                    """SELECT st.step, a.kind, st.state, st.setpoint_c FROM actuator_states st
                       JOIN actuators a ON a.id = st.actuator_id
                       WHERE st.run_id = :r AND a.room_id = :room AND st.step >= :since"""),
                    {"r": rid, "room": room_id, "since": since}):
                if r.step in readings:
                    prefix = DEVICE_KINDS[r.kind]
                    readings[r.step][f"{prefix}_state"] = r.state
                    if prefix == "ac":
                        readings[r.step]["ac_setpoint_c"] = r.setpoint_c
            for r in s.execute(text(
                    """SELECT step, headcount FROM occupancy_estimates
                       WHERE run_id = :r AND room_id = :room AND step >= :since"""),
                    {"r": rid, "room": room_id, "since": since}):
                if r.step in readings:
                    readings[r.step]["headcount"] = r.headcount
            # Window States are stored on change: carry the last one of each step forward
            # (by step, because a change at a step boundary belongs to the new step).
            changes = list(s.execute(text(
                """SELECT step, state FROM window_states WHERE run_id = :r AND room_id = :room
                   ORDER BY simulated_at"""), {"r": rid, "room": room_id}))
            ordered = [readings[k] for k in sorted(readings)]
            i, state = 0, None
            for row in ordered:
                while i < len(changes) and changes[i].step <= row["step"]:
                    state = changes[i].state
                    i += 1
                row["window_state"] = state
            return {**run, "room_id": room_id, "readings": ordered}

    def quantity_history(self, room_id: str, quantity: str, frm: datetime | None, to: datetime | None,
                         run_id: str | None, limits_of: Callable[[str], dict[str, Any]],
                         minutes: int | None = None) -> dict[str, Any]:
        """One Room Quantity over a time frame, with the periods outside its limits (UR-UX-04).

        ``frm`` and ``to`` default to the first and last minute of the run's data;
        ``minutes`` without ``frm`` is the last that many minutes up to ``to``.
        ``limits_of(run_id)`` gives the per-room limits (the ones the run started with,
        as on the comparison page).
        """
        with self._session() as s:
            run = self.resolve_run(s, run_id)
            rid = run["run_id"]
            if s.execute(text("SELECT 1 FROM rooms WHERE id = :room"), {"room": room_id}).first() is None:
                raise KeyError(room_id)
            room_limits = limits_of(rid).get(room_id)
            limits = history.limits_for(quantity, room_limits) if room_limits is not None else None
            # First and last step through the (run_id, step) index; min/max(simulated_at) would scan.
            ends = [s.execute(text(f"""SELECT simulated_at FROM telemetry WHERE run_id = :r
                                         ORDER BY step {order} LIMIT 1"""), {"r": rid}).scalar()
                    for order in ("ASC", "DESC")]
            available = None if ends[0] is None else {"from": ends[0] - history.STEP, "to": ends[1]}
            end = to or (available["to"] if available else None)
            start = frm or (end - timedelta(minutes=minutes) if minutes and end else None)                 or (available["from"] if available else None)
            body = {**run, "room_id": room_id, "quantity": quantity,
                    "limits": limits.as_dict() if limits else None,
                    "available": _iso_all(available) if available else None,
                    "from": _iso(start), "to": _iso(end), "bucket_minutes": 1, "points": [], "outside": [],
                    "outside_minutes": 0, "minutes_with_data": 0, "states": {}}
            if start is None or end is None or end <= start:
                return body
            frame = {"r": rid, "room": room_id, "from": start, "to": end}
            samples = [history.Sample(r.step, r.simulated_at, r.value) for r in s.execute(text(
                """SELECT t.step, t.simulated_at, t.value FROM telemetry t
                   WHERE t.run_id = :r AND t.quantity = :q AND t.valid
                     AND t.sensor_id IN (SELECT id FROM sensors WHERE room_id = :room)
                     AND t.simulated_at > :from AND t.simulated_at <= :to
                   ORDER BY t.step"""), {**frame, "q": quantity})]
            reports: dict[str, list[tuple[int, datetime, str]]] = {}
            for r in s.execute(text("SELECT kind FROM actuators WHERE room_id = :room ORDER BY kind"), {"room": room_id}):
                reports[DEVICE_KINDS[r.kind]] = []
            for r in s.execute(text(
                    """SELECT a.kind, st.step, st.simulated_at, st.state FROM actuator_states st
                       JOIN actuators a ON a.id = st.actuator_id
                       WHERE st.run_id = :r AND a.room_id = :room AND st.state = 'on'
                         AND st.simulated_at > :from AND st.simulated_at <= :to
                       ORDER BY a.kind, st.step"""), frame):          # On reports only: the gaps are Standby
                reports[DEVICE_KINDS[r.kind]].append((r.step, r.simulated_at, r.state))
            changes = [(r.simulated_at, r.state) for r in s.execute(text(
                """SELECT simulated_at, state FROM window_states WHERE run_id = :r AND room_id = :room
                   AND simulated_at <= :to ORDER BY simulated_at"""), frame)]
        last = min(end, available["to"]) if available else end
        periods = history.outside_periods(samples, limits)
        bucket = history.bucket_minutes((end - start).total_seconds() / 60)
        states = {kind: history.on_intervals(rows) for kind, rows in reports.items()}
        states["window"] = history.window_intervals(changes, start, last)
        body.update({
            "bucket_minutes": bucket,
            "points": [{**p, "simulated_at": _iso(p["simulated_at"])} for p in history.thin(samples, start, bucket)],
            "outside": [{**p, "from": _iso(p["from"]), "to": _iso(p["to"])} for p in periods],
            "outside_minutes": sum(p["minutes"] for p in periods),
            "minutes_with_data": len(samples),
            "states": {kind: [_iso_all(i) for i in items] for kind, items in states.items()},
        })
        return body

    # ---------------------------------------------------------------- recommendations and energy

    def recommendations(self, run_id: str | None = None, since: int | None = None,
                        limit: int = 100) -> dict[str, Any]:
        """Commands with their Recommendation after the cursor ``since`` (UR-RC-01/02)."""
        with self._session() as s:
            run = self.resolve_run(s, run_id)
            rows = list(s.execute(text(
                """SELECT c.seq, c.id, c.step, c.published_at, c.actuator_id, a.room_id, c.state,
                          c.setpoint_c, c.source, c.reason, c.reason_code, c.confirmed_at
                   FROM commands c JOIN actuators a ON a.id = c.actuator_id
                   WHERE c.run_id = :r AND c.seq > :since ORDER BY c.seq LIMIT :limit"""),
                {"r": run["run_id"], "since": since or 0, "limit": limit}))
            items = [{"recommendation_id": r.seq, "command_id": r.id, "step": r.step,
                      "issued_at": _iso(r.published_at), "room_id": r.room_id, "actuator_id": r.actuator_id,
                      "operating_state": r.state, "setpoint_c": r.setpoint_c, "source": r.source,
                      "reason": r.reason, "reason_code": r.reason_code, "confirmed": r.confirmed_at is not None,
                      "confirmed_at": _iso(r.confirmed_at)} for r in rows]
            return {**run, "items": items, "next": items[-1]["recommendation_id"] if items else (since or 0)}

    def alerts(self, run_id: str | None = None, since: datetime | None = None, limit: int = 200) -> dict[str, Any]:
        """Alerts raised or cleared after the cursor ``since`` (a Simulated Time) and every Alert still
        active (UR-AL-04, UR-AL-05). ``next`` is the newest raised/cleared time seen."""
        def item(r):
            return {"alert_id": r.id, "kind": r.kind, "code": alert_code(r.kind, r.message), "severity": r.severity,
                    "room_id": r.room_id, "sensor_id": r.sensor_id, "actuator_id": r.actuator_id,
                    "message": r.message, "raised_at": _iso(r.raised_at), "cleared_at": _iso(r.cleared_at)}

        with self._session() as s:
            run = self.resolve_run(s, run_id)
            cols = "id, kind, severity, room_id, sensor_id, actuator_id, message, raised_at, cleared_at"
            floor_time = since or datetime(1970, 1, 1, tzinfo=FLOOR_TZ)
            rows = list(s.execute(text(
                f"""SELECT {cols}, greatest(raised_at, coalesce(cleared_at, raised_at)) AS changed_at
                    FROM alerts WHERE run_id = :r AND (raised_at > :since OR cleared_at > :since)
                    ORDER BY changed_at, id LIMIT :limit"""),
                {"r": run["run_id"], "since": floor_time, "limit": limit}))
            new = [item(r) for r in rows]
            active = [item(r) for r in s.execute(text(
                f"SELECT {cols} FROM alerts WHERE run_id = :r AND cleared_at IS NULL ORDER BY id"),
                {"r": run["run_id"]})]
            nxt = _iso(rows[-1].changed_at) if rows else (_iso(since) if since else None)
            return {**run, "items": new, "active": active, "next": nxt}

    def energy(self, run_id: str | None = None) -> dict[str, Any]:
        """Energy per Simulated Day, Room and Actuator; a step counts for the day it starts in (UR-UX-05)."""
        with self._session() as s:
            run = self.resolve_run(s, run_id)
            rows = s.execute(text(
                """SELECT ((e.simulated_at - interval '60 seconds') AT TIME ZONE :tz)::date AS day,
                          a.room_id, e.actuator_id, sum(e.energy_wh) AS wh
                   FROM energy_readings e JOIN actuators a ON a.id = e.actuator_id
                   WHERE e.run_id = :r GROUP BY 1, 2, 3 ORDER BY 1, 2, 3"""),
                {"r": run["run_id"], "tz": FLOOR_TZ.key})
            days: dict[str, dict[str, Any]] = {}
            for r in rows:
                day = days.setdefault(r.day.isoformat(), {"day": r.day.isoformat(), "total_wh": 0.0, "rooms": {}})
                room = day["rooms"].setdefault(r.room_id, {"room_id": r.room_id, "total_wh": 0.0, "actuators": {}})
                room["actuators"][r.actuator_id] = float(r.wh)
                room["total_wh"] += float(r.wh)
                day["total_wh"] += float(r.wh)
            for day in days.values():
                day["rooms"] = list(day["rooms"].values())
            return {**run, "days": list(days.values())}
