"""Load one generated mock week into the core tables so the OccupancyEstimator can run
before DataAcquisition exists.

    bash ml/make_dataset.sh 1                                # -> data/generated/measured/ml-s1.*
    cd backend && python -m scripts.seed_occupancy_fixture --week ml-s1 --run-id seed-ml-s1 --minutes 720

Writes rooms, sensors, actuators, the scenario and its timetable, a ``running``
run, and the first ``--minutes`` simulated minutes of telemetry, actuator
states, window states, card reads and ground-truth headcounts. Every insert is
``ON CONFLICT DO NOTHING``, so the script can be re-run. With ``--stream N`` it
inserts the floor rows N simulated minutes at a time, sleeping ``--pause``
seconds in between, which lets the running backend estimate step by step.

The data are MOCK (see data/README.md); the script is a development aid, not
part of the product.
"""

from __future__ import annotations

import argparse
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import yaml
from sqlalchemy import create_engine
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.config import DATABASE_URL
from app.models import (
    Actuator,
    ActuatorState,
    CardReadEvent,
    GroundTruthHeadcount,
    Room,
    Run,
    Scenario,
    Sensor,
    Telemetry,
    TimetableEntry,
    WindowState,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
MEASURED_DIR = REPO_ROOT / "data" / "generated" / "measured"

QUANTITIES = ["temperature_c", "relative_humidity_pct", "co2_ppm", "pm25_ugm3"]
SENSOR_OF = {"temperature_c": "th", "relative_humidity_pct": "th", "co2_ppm": "aq", "pm25_ugm3": "aq"}
# Rated powers of SDD Table 12 / docs/contracts/simulator-v1.md section 1.
AC_POWER_W = {"head": 3500 / 3, "office": 2500 / 3, "classroom": 7000 / 3}
VENT_POWER_W, PURIFIER_POWER_W = 300.0, 40.0
ROOM_NAMES = {"head": ("Bölüm Başkanı Odası", "Head of Department Office"),
              "office": ("Öğretim Üyesi Ofisi", "Faculty Office"),
              "classroom": ("Derslik", "Classroom")}
ROOM_SIZE = {"head": (5.0, 5.0, 3.0), "office": (5.0, 3.0, 3.0), "classroom": (10.0, 7.0, 3.0)}


def room_kind(room_id: str) -> str:
    if room_id == "head-office":
        return "head"
    return "classroom" if room_id.startswith("classroom") else "office"


BATCH_ROWS = 5000                 # PostgreSQL allows at most 65535 bind parameters per statement


def upsert(session: Session, model, rows: list[dict]) -> int:
    inserted = 0
    for i in range(0, len(rows), BATCH_ROWS):
        batch = rows[i:i + BATCH_ROWS]
        result = session.execute(insert(model).values(batch).on_conflict_do_nothing())
        inserted += result.rowcount if result.rowcount is not None and result.rowcount >= 0 else len(batch)
    return inserted


def load_week(prefix: Path):
    log = pd.read_csv(f"{prefix}.csv", comment="#", parse_dates=["simulated_at"])
    timetable = pd.read_csv(f"{prefix}.timetable.csv", comment="#")
    events = pd.read_csv(f"{prefix}.events.csv", comment="#", parse_dates=["time"])
    config = yaml.safe_load(Path(f"{prefix}.config.yaml").read_text(encoding="utf-8"))
    return log, timetable, events, config


def reference_rows(config: dict, room_ids: list[str]) -> tuple[list, list, list]:
    rooms, sensors, actuators = [], [], []
    for room_id in room_ids:
        kind = room_kind(room_id)
        w, d, h = ROOM_SIZE[kind]
        rooms.append({"id": room_id, "kind": kind, "name_tr": ROOM_NAMES[kind][0], "name_en": ROOM_NAMES[kind][1],
                      "width_m": w, "depth_m": d, "height_m": h,
                      "capacity": int(config["room_capacity"].get(room_id, 3))})
        sensors += [{"id": f"{room_id}.th", "room_id": room_id, "kind": "temperature"},
                    {"id": f"{room_id}.aq", "room_id": room_id, "kind": "air_quality"},
                    {"id": f"{room_id}.window", "room_id": room_id, "kind": "window"}]
        actuators += [{"id": f"{room_id}.ac", "room_id": room_id, "kind": "ac", "rated_power_w": AC_POWER_W[kind]},
                      {"id": f"{room_id}.purifier", "room_id": room_id, "kind": "purifier",
                       "rated_power_w": PURIFIER_POWER_W}]
        if kind == "classroom":
            actuators.append({"id": f"{room_id}.vent", "room_id": room_id, "kind": "ventilation",
                              "rated_power_w": VENT_POWER_W})
    return rooms, sensors, actuators


def floor_rows(run_id: str, chunk: pd.DataFrame) -> dict[type, list[dict]]:
    """Telemetry, actuator, window and ground-truth rows of a slice of the Evaluation Log."""
    tele, act, win, truth = [], [], [], []
    for r in chunk.itertuples(index=False):
        step, at, room = int(r.step), r.simulated_at.to_pydatetime(), r.room_id
        tag = f"seed-{step:07d}-{room}"
        for q in QUANTITIES:
            tele.append({"run_id": run_id, "message_id": f"{tag}-t", "step": step,
                         "sensor_id": f"{room}.{SENSOR_OF[q]}", "quantity": q,
                         "value": float(getattr(r, f"measured_{q}")), "simulated_at": at, "valid": True})
        reports = [("ac", r.ac_state, r.ac_setpoint_c), ("purifier", r.purifier_state, None)]
        if isinstance(r.vent_state, str) and r.vent_state:
            reports.append(("vent", r.vent_state, None))
        for kind, state, setpoint in reports:
            act.append({"run_id": run_id, "message_id": f"{tag}-a-{kind}", "step": step,
                        "actuator_id": f"{room}.{kind}", "state": state,
                        "setpoint_c": None if setpoint is None or pd.isna(setpoint) else float(setpoint),
                        "last_command_id": None, "simulated_at": at})
        win.append({"run_id": run_id, "message_id": f"{tag}-w", "step": step, "room_id": room,
                    "state": r.window_state, "simulated_at": at})
        truth.append({"run_id": run_id, "room_id": room, "headcount": int(r.ground_truth_headcount),
                      "simulated_at": at})
    return {Telemetry: tele, ActuatorState: act, WindowState: win, GroundTruthHeadcount: truth}


def card_rows(run_id: str, events: pd.DataFrame, log: pd.DataFrame) -> list[dict]:
    reads = events[events["event"] == "card_read"].sort_values("time")
    t0 = log["simulated_at"].min()
    rows = []
    for i, e in enumerate(reads.itertuples(index=False)):
        step = max(0, int((e.time - t0).total_seconds() // 60))
        rows.append({"run_id": run_id, "message_id": f"seed-card-{i:06d}", "step": step, "role": e.role,
                     "pseudonym": e.pseudonym, "attributed_room_id": None, "simulated_at": e.time.to_pydatetime()})
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--week", default="ml-s1", help="prefix under data/generated/measured/ (default ml-s1)")
    parser.add_argument("--run-id", default=None, help="run id to seed (default seed-<week>)")
    parser.add_argument("--minutes", type=int, default=720, help="simulated minutes to load (default 720)")
    parser.add_argument("--stream", type=int, default=0, help="insert floor rows N minutes at a time")
    parser.add_argument("--pause", type=float, default=1.0, help="seconds between streamed chunks")
    parser.add_argument("--database-url", default=DATABASE_URL)
    args = parser.parse_args()

    run_id = args.run_id or f"seed-{args.week}"
    log, timetable, events, config = load_week(MEASURED_DIR / args.week)
    log = log.sort_values(["step", "room_id"])
    log = log[log["step"] < args.minutes]
    room_ids = sorted(log["room_id"].unique(), key=lambda r: (room_kind(r), r))
    scenario_id = str(config["scenario_id"])
    now = datetime.now(timezone.utc)

    engine = create_engine(args.database_url.replace("postgresql://", "postgresql+psycopg://", 1))
    with Session(engine) as s:
        rooms, sensors, actuators = reference_rows(config, room_ids)
        upsert(s, Room, rooms)
        upsert(s, Sensor, sensors)
        upsert(s, Actuator, actuators)
        upsert(s, Scenario, [{
            "id": scenario_id, "seed": int(config["seed"]),
            "occupancy": {"attendance_rate": config["attendance_rate"],
                          "office_assignment": config["office_assignment"], "source": f"{args.week} (MOCK)"},
            "weather_profile": {}, "faults": {}, "created_at": now,
        }])
        # timetable has no natural key; only fill it the first time the scenario is seeded.
        has_timetable = s.query(TimetableEntry.id).filter_by(scenario_id=scenario_id).first() is not None
        upsert(s, TimetableEntry, [] if has_timetable else [{
            "scenario_id": scenario_id, "room_id": t.classroom, "course": f"course-{i}",
            "starts_at": datetime.fromisoformat(t.class_start), "ends_at": datetime.fromisoformat(t.class_end),
            "enrolment": int(t.enrolment), "projector": False,
        } for i, t in enumerate(timetable.itertuples(index=False))])
        upsert(s, Run, [{
            "id": run_id, "scenario_id": scenario_id, "seed": int(config["seed"]), "mode": "twin",
            "state": "running", "speed_up": 600, "settings_snapshot": {}, "requested_at": now, "started_at": now,
        }])
        upsert(s, CardReadEvent, card_rows(run_id, events, log))
        s.commit()
        print(f"run {run_id}: scenario {scenario_id}, {len(rooms)} rooms, {len(timetable)} classes")

        chunk_minutes = args.stream if args.stream > 0 else args.minutes
        for start in range(0, args.minutes, chunk_minutes):
            chunk = log[(log["step"] >= start) & (log["step"] < start + chunk_minutes)]
            if chunk.empty:
                break
            counts = {model.__tablename__: upsert(s, model, rows) for model, rows in floor_rows(run_id, chunk).items()}
            s.commit()
            print(f"steps {start}-{start + chunk_minutes - 1}: rows sent {counts} (repeats are ignored)")
            if args.stream > 0:
                time.sleep(args.pause)


if __name__ == "__main__":
    main()
