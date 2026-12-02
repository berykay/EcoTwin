"""Scenario files EcoTwin may read before a run (IF-07, contract section 9).

Only config.yaml, timetable.csv and weather.csv: occupancy.csv and faults.yaml
belong to the Simulator, because they give away the true Headcount and the
faults. The rooms, sensors and actuators follow from config.yaml and the
identifiers of contract section 1.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

# Rated powers of SDD Table 12 / contract section 1 (electrical power of the AC = thermal / COP 3).
AC_POWER_W = {"head": 3500 / 3, "office": 2500 / 3, "classroom": 7000 / 3}
VENT_POWER_W, PURIFIER_POWER_W = 300.0, 40.0
ROOM_NAMES = {"head": ("Bölüm Başkanı Odası", "Head of Department Office"),
              "office": ("Öğretim Üyesi Ofisi", "Faculty Office"),
              "classroom": ("Derslik", "Classroom")}
ROOM_SIZE = {"head": (5.0, 5.0, 3.0), "office": (5.0, 3.0, 3.0), "classroom": (10.0, 7.0, 3.0)}


class ScenarioNotFound(LookupError):
    pass


def room_kind(room_id: str) -> str:
    if room_id == "head-office":
        return "head"
    return "classroom" if room_id.startswith("classroom") else "office"


def reference_rows(room_capacity: dict[str, int]) -> tuple[list[dict], list[dict], list[dict]]:
    """Rows of rooms, sensors and actuators for the Rooms of a scenario."""
    rooms, sensors, actuators = [], [], []
    for room_id, capacity in sorted(room_capacity.items()):
        kind = room_kind(room_id)
        w, d, h = ROOM_SIZE[kind]
        rooms.append({"id": room_id, "kind": kind, "name_tr": ROOM_NAMES[kind][0], "name_en": ROOM_NAMES[kind][1],
                      "width_m": w, "depth_m": d, "height_m": h, "capacity": int(capacity)})
        sensors += [{"id": f"{room_id}.th", "room_id": room_id, "kind": "temperature"},
                    {"id": f"{room_id}.aq", "room_id": room_id, "kind": "air_quality"},
                    {"id": f"{room_id}.window", "room_id": room_id, "kind": "window"},
                    # the energy meter of the Room's devices (URD: a Sensor); its readings come with
                    # the actuator report, so its silence is that report's silence (UR-DA-07)
                    {"id": f"{room_id}.meter", "room_id": room_id, "kind": "energy"}]
        actuators += [{"id": f"{room_id}.ac", "room_id": room_id, "kind": "ac", "rated_power_w": AC_POWER_W[kind]},
                      {"id": f"{room_id}.purifier", "room_id": room_id, "kind": "purifier",
                       "rated_power_w": PURIFIER_POWER_W}]
        if kind == "classroom":
            actuators.append({"id": f"{room_id}.vent", "room_id": room_id, "kind": "ventilation",
                              "rated_power_w": VENT_POWER_W})
    return rooms, sensors, actuators


@dataclass
class ScenarioFiles:
    scenario_id: str
    seed: int
    start: datetime
    config: dict[str, Any]
    timetable: list[dict[str, Any]]
    weather: list[dict[str, Any]]


def find_dir(scenario_id: str, data_dir: Path) -> Path:
    """data/scenarios/{id}/, else data/fixtures/{id}/ (contract section 9)."""
    for parent in ("scenarios", "fixtures"):
        folder = data_dir / parent / scenario_id
        if (folder / "config.yaml").is_file():
            return folder
    raise ScenarioNotFound(f"scenario {scenario_id!r} not found under {data_dir}")


def _rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(line for line in f if not line.startswith("#")))


def load(scenario_id: str, data_dir: Path) -> ScenarioFiles:
    folder = find_dir(scenario_id, data_dir)
    config = yaml.safe_load((folder / "config.yaml").read_text(encoding="utf-8"))
    timetable = [{"room_id": r["classroom"], "starts_at": datetime.fromisoformat(r["class_start"]),
                  "ends_at": datetime.fromisoformat(r["class_end"]), "enrolment": int(r["enrolment"])}
                 for r in _rows(folder / "timetable.csv")]
    weather_path = folder / "weather.csv"
    weather = _rows(weather_path) if weather_path.is_file() else []
    return ScenarioFiles(str(config.get("scenario_id", scenario_id)), int(config["seed"]),
                         datetime.fromisoformat(str(config["start"])), config, timetable, weather)
