"""ReportingEvaluation: a Twin Run against a Baseline Run from their Evaluation Logs (UR-UX-06, IF-12).

The Simulator writes ``data/generated/evaluation-logs/{run_id}.csv`` for every run
(docs/contracts/simulator-v1.md, section 8): true room values, true Headcount and
the energy of every device. EcoTwin never reads it during a run; after both runs
have finished, this module compares them over the steps both logs cover, so a
Twin Run stopped half way is still compared fairly with the same part of the week.
Minutes the twin never saw (skipped by a fast-forward, when the schedule ran the
devices) are left out of both runs.

- Energy: all devices of all Rooms, in kWh (UR-PM-01); saving = 1 - twin / baseline.
- Occupied Minutes: steps with a true Headcount above 0. The Headcount comes from the
  scenario, so it is the same in both runs.
- Comfort compliance (UR-PF-02): Occupied Minutes with the true temperature inside the
  Room's Comfort Band. Air quality compliance (UR-PF-03, UR-PF-04): Occupied Minutes with
  CO2 and PM2.5 below the Room's limits; each limit is also reported on its own.
- A Room without Occupied Minutes has no compliance (null).
"""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.twin.control import RoomLimits
from app.twin.store import floor_order

LOG_DIR = Path("generated") / "evaluation-logs"
RUN_ID = re.compile(r"^[A-Za-z0-9._-]{1,128}$")
ENERGY_COLUMNS = ("ac_energy_wh", "vent_energy_wh", "purifier_energy_wh")


class LogMissing(LookupError):
    """No Evaluation Log for the run (not written yet, or on another machine)."""


class LogInvalid(ValueError):
    """The log is not an Evaluation Log of the expected kind."""


@dataclass
class EvaluationLog:
    run_id: str
    scenario_id: str
    run_type: str
    # (step, room_id) -> (simulated_at, temperature, co2, pm25, headcount, energy_wh)
    rows: dict[tuple[int, str], tuple[str, float, float, float, int, float]] = field(default_factory=dict)
    seed: int | None = None


def log_path(data_dir: Path, run_id: str) -> Path:
    if not RUN_ID.match(run_id):
        raise LogMissing(run_id)
    return Path(data_dir) / LOG_DIR / f"{run_id}.csv"


def _float(value: str) -> float:
    return float(value) if value not in ("", None) else 0.0


def read_log(path: Path) -> EvaluationLog:
    """Read one Evaluation Log; a cut last line (a log still being written) is skipped."""
    if not path.is_file():
        raise LogMissing(path.name)
    return _read_cached(str(path), path.stat().st_mtime_ns, path.stat().st_size)


@lru_cache(maxsize=8)
def _read_cached(path: str, _mtime: int, _size: int) -> EvaluationLog:
    header: dict[str, str] = {}
    rows: dict[tuple[int, str], tuple[str, float, float, float, int, float]] = {}
    with open(path, encoding="utf-8", newline="") as handle:
        lines = (line for line in handle if not (line.startswith("#") and _header(line, header)))
        reader = csv.DictReader(lines)
        missing = {"step", "simulated_at", "room_id", "temperature_c", "co2_ppm", "pm25_ugm3",
                   "ground_truth_headcount", *ENERGY_COLUMNS} - set(reader.fieldnames or ())
        if missing:
            raise LogInvalid(f"{Path(path).name}: columns {sorted(missing)} missing")
        for row in reader:
            try:
                key = (int(row["step"]), row["room_id"])
                rows[key] = (row["simulated_at"], float(row["temperature_c"]), float(row["co2_ppm"]),
                             float(row["pm25_ugm3"]), int(row["ground_truth_headcount"]),
                             sum(_float(row[c]) for c in ENERGY_COLUMNS))
            except (TypeError, ValueError, KeyError):
                continue      # a line cut off at the end of a log still being written

    for name in ("run_id", "scenario_id", "seed", "run_type"):
        if name not in header:
            raise LogInvalid(f"{Path(path).name}: header line '# {name}:' missing")
    if header["run_id"] != Path(path).stem:       # a renamed or copied log would be taken for another run
        raise LogInvalid(f"{Path(path).name}: the log belongs to run {header['run_id']!r}")
    try:
        seed = int(header["seed"])
    except ValueError:
        raise LogInvalid(f"{Path(path).name}: seed {header['seed']!r} is not a number") from None
    return EvaluationLog(header["run_id"], header["scenario_id"], header["run_type"], rows, seed)
  

def _header(line: str, header: dict[str, str]) -> bool:
    name, _, value = line[1:].partition(":")
    if value:
        header[name.strip()] = value.strip()
    return True


def _pct(part: int, whole: int) -> float | None:
    return round(100.0 * part / whole, 1) if whole else None


def compare(twin: EvaluationLog, baseline: EvaluationLog, limits: dict[str, RoomLimits],
            seen_steps: set[int] | None = None) -> dict[str, Any]:
    """seen_steps: the steps the twin received (from its floor data); None or empty compares every step."""
    if twin.run_type != "twin" or baseline.run_type != "baseline":
        raise LogInvalid("the first log must be a twin run and the second a baseline run")
    if twin.scenario_id != baseline.scenario_id:
        raise LogInvalid(f"different scenarios: {twin.scenario_id} and {baseline.scenario_id}")
    if twin.seed != baseline.seed:               
        raise LogInvalid(f"different seeds: {twin.seed} and {baseline.seed}")  
    common = set(twin.rows) & set(baseline.rows)
    keys = sorted(k for k in common if not seen_steps or k[0] in seen_steps)
    skipped = len({k[0] for k in common}) - len({k[0] for k in keys})
    if not keys:
        raise LogInvalid("the two logs share no step the twin saw")
    energy = {"twin": 0.0, "baseline": 0.0}
    rooms: dict[str, dict[str, int]] = {}
    for key in keys:
        t, b = twin.rows[key], baseline.rows[key]
        energy["twin"] += t[5]
        energy["baseline"] += b[5]
        room = rooms.setdefault(key[1], {"occupied": 0, "comfort_t": 0, "comfort_b": 0, "aq_t": 0, "aq_b": 0,
                                         "co2_t": 0, "co2_b": 0, "pm_t": 0, "pm_b": 0})
        if t[4] <= 0:
            continue
        room["occupied"] += 1
        lim = limits.get(key[1], RoomLimits())
        for suffix, (_, temp, co2, pm, _, _) in (("t", t), ("b", b)):
            comfort = lim.comfort_min_c <= temp <= lim.comfort_max_c
            co2_ok, pm_ok = co2 < lim.co2_limit_ppm, pm < lim.pm25_limit_ugm3
            room[f"comfort_{suffix}"] += comfort
            room[f"co2_{suffix}"] += co2_ok
            room[f"pm_{suffix}"] += pm_ok
            room[f"aq_{suffix}"] += co2_ok and pm_ok
    steps = sorted({k[0] for k in keys})
    twin_kwh, baseline_kwh = energy["twin"] / 1000, energy["baseline"] / 1000
    first_end = datetime.fromisoformat(twin.rows[keys[0]][0])     # simulated_at is the end of a step
    return {
        "scenario_id": twin.scenario_id,
        "twin_run_id": twin.run_id, "baseline_run_id": baseline.run_id,
        "steps_compared": len(steps),
        "steps_skipped": skipped,
        "simulated_from": (first_end - timedelta(minutes=1)).isoformat(),
        "simulated_to": twin.rows[keys[-1]][0],
        "energy_kwh": {"twin": round(twin_kwh, 2), "baseline": round(baseline_kwh, 2),
                       "saving_pct": round(100 * (1 - twin_kwh / baseline_kwh), 1) if baseline_kwh > 0 else None},
        "rooms": [
            {"room_id": room_id, "occupied_minutes": r["occupied"],
             "comfort_compliance_pct": {"twin": _pct(r["comfort_t"], r["occupied"]),
                                        "baseline": _pct(r["comfort_b"], r["occupied"])},
             "air_quality_compliance_pct": {"twin": _pct(r["aq_t"], r["occupied"]),
                                            "baseline": _pct(r["aq_b"], r["occupied"])},
             "co2_compliance_pct": {"twin": _pct(r["co2_t"], r["occupied"]), "baseline": _pct(r["co2_b"], r["occupied"])},
             "pm25_compliance_pct": {"twin": _pct(r["pm_t"], r["occupied"]), "baseline": _pct(r["pm_b"], r["occupied"])}}
            for room_id, r in sorted(rooms.items(), key=lambda item: floor_order(item[0]))
        ],
    }
