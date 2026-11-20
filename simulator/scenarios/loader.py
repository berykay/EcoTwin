"""Reader and validator of the Scenario files of IF-07 (UR-SM-05, UR-SM-11, UR-SM-20).

Format: docs/contracts/simulator-v1.md, section 9. A Scenario is looked up in
data/scenarios/<scenario_id>/ and then in data/fixtures/<scenario_id>/. Lines
starting with '#' are comments. A wrong file stops with "file:line: problem";
the loader never guesses.
"""

import csv
import math
from bisect import bisect_right
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

import yaml

from models.faults import SENSOR_FAULTS, Fault
from scenarios import defaults as d

DEFAULT_DATA_DIR = Path(__file__).resolve().parents[2] / "data"
OCCUPANCY_EVENTS = ("arrive", "leave", "window_open", "window_close", "card_read")
ROLES = ("student", "professor")


class ScenarioError(Exception):
    pass


@dataclass(frozen=True)
class WeatherRow:
    time: datetime
    temperature_c: float
    relative_humidity_pct: float
    pm25_ugm3: float | None      # None: use the default daily profile


@dataclass(frozen=True)
class OccupancyEvent:
    time: datetime
    room_id: str | None          # None for card reads (building entrance)
    event: str
    role: str | None
    pseudonym: str | None
    count: int | None


@dataclass(frozen=True)
class Scenario:
    scenario_id: str
    start: datetime
    days: int
    seed: int
    attendance_rate: float
    room_ids: list
    room_capacity: dict
    office_assignment: dict
    timetable: list              # dicts: classroom, class_start, class_end, enrolment
    weather: list                # WeatherRow, increasing time
    occupancy: list              # OccupancyEvent, non-decreasing time
    faults: tuple = ()           # models.faults.Fault from the optional faults.yaml

    @property
    def steps(self):
        return self.days * 24 * 3600 // d.STEP_SECONDS


@dataclass(frozen=True)
class Weather:
    """Outdoor conditions of one step."""

    temperature_c: float
    relative_humidity_pct: float
    pm25_ugm3: float


def room_ids(faculty_offices):
    return (["head-office"]
            + [f"office-{n}" for n in range(1, faculty_offices + 1)]
            + ["classroom-1", "classroom-2"])


def load_scenario(scenario_id, data_dir=DEFAULT_DATA_DIR):
    folder = find_scenario(scenario_id, Path(data_dir))
    config = _read_config(folder / "config.yaml", scenario_id)
    rooms = room_ids(config["faculty_offices"])
    end = config["start"] + timedelta(days=config["days"])
    return Scenario(
        scenario_id=scenario_id,
        start=config["start"],
        days=config["days"],
        seed=config["seed"],
        attendance_rate=config["attendance_rate"],
        room_ids=rooms,
        room_capacity=config["room_capacity"],
        office_assignment=config["office_assignment"],
        timetable=_read_timetable(folder / "timetable.csv", rooms),
        weather=_read_weather(folder / "weather.csv", config["start"], end),
        occupancy=_read_occupancy(folder / "occupancy.csv", rooms),
        faults=_read_faults(folder / "faults.yaml", rooms),
    )


def find_scenario(scenario_id, data_dir):
    for parent in ("scenarios", "fixtures"):
        folder = data_dir / parent / scenario_id
        if folder.is_dir():
            return folder
    raise ScenarioError(f"scenario {scenario_id!r} not found in {data_dir}/scenarios or {data_dir}/fixtures")


def weather_at(scenario, time):
    """Outdoor conditions at `time`, linearly interpolated between rows (UR-SM-20)."""
    rows = scenario.weather
    index = bisect_right([row.time for row in rows], time) - 1
    index = max(0, min(index, len(rows) - 2))
    before, after = rows[index], rows[index + 1]
    share = (time - before.time) / (after.time - before.time)

    def between(a, b):
        return a + (b - a) * share

    if before.pm25_ugm3 is None or after.pm25_ugm3 is None:
        pm25 = d.default_outdoor_pm25_ugm3(time.hour + time.minute / 60)
    else:
        pm25 = between(before.pm25_ugm3, after.pm25_ugm3)
    return Weather(
        temperature_c=between(before.temperature_c, after.temperature_c),
        relative_humidity_pct=between(before.relative_humidity_pct, after.relative_humidity_pct),
        pm25_ugm3=pm25,
    )


# --- config.yaml -----------------------------------------------------------------

def _read_config(path, scenario_id):
    if not path.is_file():
        raise ScenarioError(f"{path}: file missing")
    try:
        config = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ScenarioError(f"{path}: not valid YAML: {exc}") from exc
    if not isinstance(config, dict):
        raise ScenarioError(f"{path}: expected a mapping")

    def need(key, check, what):
        if key not in config:
            raise ScenarioError(f"{path}: missing key {key!r}")
        value = config[key]
        if not check(value):
            raise ScenarioError(f"{path}: {key} must be {what}, got {value!r}")
        return value

    need("scenario_id", lambda v: v == scenario_id, f"the folder name {scenario_id!r}")
    start = config.get("start")
    if isinstance(start, str):
        start = _parse_time(start)
    if not isinstance(start, datetime) or start.utcoffset() is None:
        raise ScenarioError(f"{path}: start must be an ISO 8601 time with a time zone")
    offices = need("faculty_offices", lambda v: _is_int(v) and 1 <= v <= 20, "an integer from 1 to 20")
    rooms = room_ids(offices)
    assignment = config.get("office_assignment") or {}
    for pseudonym, room in assignment.items():
        if room not in rooms or room.startswith("classroom-"):
            raise ScenarioError(f"{path}: office_assignment of {pseudonym} names unknown office {room!r}")
    return {
        "start": start,
        "days": need("days", lambda v: _is_int(v) and v >= 1, "a positive integer"),
        "seed": need("seed", _is_int, "an integer"),
        "attendance_rate": need("attendance_rate",
                                lambda v: isinstance(v, (int, float)) and 0 <= v <= 1, "between 0 and 1"),
        "faculty_offices": offices,
        "room_capacity": need("room_capacity", lambda v: isinstance(v, dict), "a mapping"),
        "office_assignment": assignment,
    }


def _read_faults(path, rooms):
    """faults.yaml (optional): a list `faults` of {type, target, start, end}."""
    if not path.is_file():
        return ()
    try:
        content = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        raise ScenarioError(f"{path}: not valid YAML: {exc}") from exc
    entries = content.get("faults") if isinstance(content, dict) else None
    if not isinstance(entries, list):
        raise ScenarioError(f"{path}: expected a list under 'faults'")
    sensors = {f"{room}.{kind}" for room in rooms for kind in ("th", "aq")}
    faults = []
    for number, entry in enumerate(entries, start=1):
        where = f"{path}: fault {number}"
        if not isinstance(entry, dict):
            raise ScenarioError(f"{where}: expected a mapping")
        if entry.get("type") not in SENSOR_FAULTS:
            raise ScenarioError(f"{where}: type must be one of {', '.join(SENSOR_FAULTS)}, got {entry.get('type')!r}")
        if entry.get("target") not in sensors:
            raise ScenarioError(f"{where}: target must be a sensor id like office-1.aq, got {entry.get('target')!r}")
        times = []
        for key in ("start", "end"):
            value = entry.get(key)
            try:
                times.append(value if isinstance(value, datetime) else _parse_time(str(value)))
            except ValueError:
                raise ScenarioError(f"{where}: invalid {key} {value!r}") from None
            if times[-1].utcoffset() is None:
                raise ScenarioError(f"{where}: {key} needs a time zone")
        if times[1] <= times[0]:
            raise ScenarioError(f"{where}: end must be after start")
        faults.append(Fault(entry["type"], entry["target"], times[0], times[1]))
    return tuple(faults)


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


# --- CSV files ---------------------------------------------------------------------

def _read_csv(path, required):
    """Rows of a CSV file without comment lines, as (line number, dict)."""
    if not path.is_file():
        raise ScenarioError(f"{path}: file missing")
    with path.open(encoding="utf-8", newline="") as file:
        lines = [(number, line) for number, line in enumerate(file, start=1)
                 if line.strip() and not line.startswith("#")]
    if not lines:
        raise ScenarioError(f"{path}: no header line")
    reader = csv.DictReader(line for _, line in lines)
    missing = [name for name in required if name not in (reader.fieldnames or [])]
    if missing:
        raise ScenarioError(f"{path}:{lines[0][0]}: missing columns {', '.join(missing)}")
    return [(number, row) for (number, _), row in zip(lines[1:], reader)]


def _parse_time(text):
    time = datetime.fromisoformat(text)
    if time.utcoffset() is None:
        raise ValueError("time zone missing")
    return time


def _text(row, name):
    """Cell text without surrounding spaces; '' if the row is too short."""
    return (row.get(name) or "").strip()


def _field(path, number, row, name, convert, optional=False):
    text = _text(row, name)
    if optional and text == "":
        return None
    try:
        value = convert(text)
    except (ValueError, TypeError):
        raise ScenarioError(f"{path}:{number}: invalid {name} {text!r}") from None
    if isinstance(value, float) and not math.isfinite(value):
        raise ScenarioError(f"{path}:{number}: invalid {name} {text!r}")
    return value


def _read_timetable(path, rooms):
    classes = []
    for number, row in _read_csv(path, ["classroom", "class_start", "class_end", "enrolment"]):
        classroom = _text(row, "classroom")
        if classroom not in rooms or not classroom.startswith("classroom-"):
            raise ScenarioError(f"{path}:{number}: unknown classroom {classroom!r}")
        start = _field(path, number, row, "class_start", _parse_time)
        end = _field(path, number, row, "class_end", _parse_time)
        enrolment = _field(path, number, row, "enrolment", int)
        if end <= start or enrolment < 0:
            raise ScenarioError(f"{path}:{number}: class_end must be after class_start and enrolment >= 0")
        classes.append({"classroom": classroom, "class_start": start,
                        "class_end": end, "enrolment": enrolment})
    return classes


def _read_weather(path, start, end):
    rows = []
    for number, row in _read_csv(path, ["time", "outdoor_temperature_c", "relative_humidity_pct"]):
        weather = WeatherRow(
            time=_field(path, number, row, "time", _parse_time),
            temperature_c=_field(path, number, row, "outdoor_temperature_c", float),
            relative_humidity_pct=_field(path, number, row, "relative_humidity_pct", float),
            pm25_ugm3=_field(path, number, row, "outdoor_pm25_ugm3", float, optional=True),
        )
        if not 0 <= weather.relative_humidity_pct <= 100:
            raise ScenarioError(f"{path}:{number}: relative_humidity_pct must be 0-100")
        if rows and not timedelta(0) < weather.time - rows[-1].time <= timedelta(hours=1):
            raise ScenarioError(f"{path}:{number}: rows must be increasing and at most 1 h apart")
        rows.append(weather)
    if len(rows) < 2 or rows[0].time > start or rows[-1].time < end:
        raise ScenarioError(f"{path}: weather must cover the whole run, {start} to {end}")
    return rows


def _read_occupancy(path, rooms):
    columns = ["time", "room_id", "event", "role", "pseudonym", "count"]
    events = []
    headcount = dict.fromkeys(rooms, 0)
    for number, row in _read_csv(path, columns):
        event = _text(row, "event")
        if event not in OCCUPANCY_EVENTS:
            raise ScenarioError(f"{path}:{number}: unknown event {event!r}")
        time = _field(path, number, row, "time", _parse_time)
        if events and time < events[-1].time:
            raise ScenarioError(f"{path}:{number}: times must not decrease")
        room = _text(row, "room_id") or None
        role = _text(row, "role") or None
        pseudonym = _text(row, "pseudonym") or None
        count = _field(path, number, row, "count", int, optional=True)

        if event == "card_read":
            if role not in ROLES or not pseudonym:
                raise ScenarioError(f"{path}:{number}: card_read needs role (student, professor) and pseudonym")
        elif room not in rooms:
            raise ScenarioError(f"{path}:{number}: unknown room_id {room!r}")
        if event in ("arrive", "leave"):
            if count is None or count < 1:
                raise ScenarioError(f"{path}:{number}: {event} needs count >= 1")
            headcount[room] += count if event == "arrive" else -count
            if headcount[room] < 0:
                raise ScenarioError(f"{path}:{number}: headcount of {room} would become negative")
        events.append(OccupancyEvent(time, room, event, role, pseudonym, count))
    return events
