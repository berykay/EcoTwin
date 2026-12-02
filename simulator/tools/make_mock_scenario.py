"""Generates the MOCK Scenario data/fixtures/mock-w46 (not real data).

    python -m tools.make_mock_scenario          # from simulator/

The content follows the scenario generator of the browser prototype
(prototype/index.html): professors arrive 08:15-09:45 and leave 16:30-18:20,
most take a lunch break, some get short visits; classes follow a fixed
timetable of 15 classes with 50-100 % attendance; windows are opened now and
then; the weather is a synthetic Ankara week in November. Sensor malfunctions
(faults.yaml) come from a Poisson process per sensor: a spike every few hours,
a dropout about once a week, a stuck sensor about once in two weeks. The same
seed always gives the same files.
"""

import math
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

from models.air import relative_humidity_pct
from scenarios.loader import DEFAULT_DATA_DIR, room_ids

SCENARIO_ID = "mock-w46"
ANKARA = timezone(timedelta(hours=3))
START = datetime(2026, 11, 9, tzinfo=ANKARA)   # a Monday
DAYS = 7
SEED = 4319
ATTENDANCE_RATE = 0.8
FACULTY_OFFICES = 6
MOCK_LINE = "# MOCK – gerçek veri değil"

# Timetable: (weekday 0 = Monday, classroom, start, end, enrolment)
CLASSES = [
    (0, "classroom-1", "09:30", "11:20", 38), (0, "classroom-2", "10:30", "12:20", 26),
    (0, "classroom-1", "13:30", "15:20", 32), (0, "classroom-2", "15:30", "17:20", 18),
    (1, "classroom-1", "08:30", "10:20", 35), (1, "classroom-2", "11:30", "13:20", 40),
    (1, "classroom-1", "14:30", "16:20", 22),
    (2, "classroom-1", "09:30", "11:20", 32), (2, "classroom-2", "13:30", "15:20", 26),
    (2, "classroom-2", "16:30", "18:20", 15),
    (3, "classroom-2", "08:30", "10:20", 22), (3, "classroom-1", "10:30", "12:20", 35),
    (3, "classroom-1", "15:30", "17:20", 18),
    (4, "classroom-1", "09:30", "11:20", 38), (4, "classroom-2", "13:30", "15:20", 15),
]

# Weather: daily mean temperature and outdoor PM2.5 factor, Monday to Sunday.
DAILY_MEAN_C = [10, 8, 11, 13, 9, 7, 9]
DAILY_PM25_FACTOR = [1.0, 1.25, 0.85, 2.1, 1.0, 0.7, 0.8]
OUTDOOR_HUMIDITY_G_KG = 5.6


def minute_of_day(text):
    hours, minutes = text.split(":")
    return int(hours) * 60 + int(minutes)


def at(day, minute):
    """Time of `minute` (may be fractional) after midnight of `day`, to the second."""
    return START + timedelta(days=day, seconds=round(minute * 60))


def outdoor_temperature_c(day, hour):
    return DAILY_MEAN_C[day] + 6 * math.sin(2 * math.pi * (hour - 9) / 24)


def outdoor_pm25_ugm3(day, hour):
    return DAILY_PM25_FACTOR[day] * (12 + 9 * math.exp(-((hour - 8.5) / 1.6) ** 2)
                                     + 11 * math.exp(-((hour - 20) / 2) ** 2))


def merge(intervals):
    """Join overlapping (start, end) intervals."""
    merged = []
    for start, end in sorted(intervals):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


class Builder:
    """Collects occupancy events as (time, order, row)."""

    ORDER = {"card_read": 0, "arrive": 1, "window_open": 2, "window_close": 3, "leave": 4}

    def __init__(self, rng):
        self.rng = rng
        self.events = []

    def pseudonym(self):
        return f"p-{self.rng.randrange(16 ** 6):06x}"

    def add(self, time, room, event, role="", pseudonym="", count=""):
        self.events.append((time, self.ORDER[event], [time.isoformat(), room, event, role, pseudonym, count]))

    def stay(self, day, room, start, end, count=1):
        self.add(at(day, start), room, "arrive", count=count)
        self.add(at(day, end), room, "leave", count=count)

    def card(self, day, minute, role, pseudonym):
        self.add(at(day, minute), "", "card_read", role=role, pseudonym=pseudonym)

    def windows(self, day, room, intervals):
        for start, end in merge(intervals):
            self.add(at(day, start), room, "window_open")
            self.add(at(day, end), room, "window_close")

    def rows(self):
        return [row for _, _, row in sorted(self.events, key=lambda e: (e[0], e[1]))]


def office_day(b, day, room, professor):
    """One weekday of one office."""
    rng = b.rng
    if rng.random() > 0.92:
        return []                                   # professor away
    arrive = 495 + rng.random() * 90
    leave = 990 + rng.random() * 110
    b.card(day, arrive - 3, "professor", professor)
    if rng.random() < 0.75:                         # lunch break
        out = 720 + rng.random() * 45
        back = out + 40 + rng.random() * 35
        b.stay(day, room, arrive, out)
        b.stay(day, room, back, leave)
        b.card(day, back - 3, "professor", professor)
    else:
        b.stay(day, room, arrive, leave)
    for _ in range(rng.randrange(3)):               # visits of students
        start = arrive + 30 + rng.random() * (leave - arrive - 80)
        count = 2 if rng.random() < 0.3 else 1
        b.stay(day, room, start, start + 10 + rng.random() * 20, count)
        for _ in range(count):
            b.card(day, start - 4, "student", b.pseudonym())
    if room == "head-office" and rng.random() < 0.5:   # meeting with three professors
        b.stay(day, room, 840, 885, 3)
        for _ in range(3):
            b.card(day, 836, "professor", b.pseudonym())
    if rng.random() < 0.35:
        start = arrive + 20 + rng.random() * (leave - arrive - 90)
        return [(start, start + 10 + rng.random() * 30)]
    return []


def class_day(b, day, room, start, end, enrolment):
    """One class: students, the lecturer and window openings."""
    rng = b.rng
    # Attendance varies widely between classes (50-100 %), so the occupancy model learns to
    # read the CO2 rise and the Card Read Events rather than the Expected Headcount alone:
    # trained on 68-90 % it missed a full class and a half-empty one by 5 persons (UR-OC-02).
    probability = 0.5 + 0.5 * rng.random()
    present = min(40, sum(rng.random() < probability for _ in range(enrolment)))
    for _ in range(present):
        arrive = start - 12 + rng.random() * 16
        b.stay(day, room, arrive, end + rng.random() * 4)
        if rng.random() > 0.05:                      # a few forget their card
            b.card(day, arrive - 3, "student", b.pseudonym())
    b.stay(day, room, start - 6, end + 5)           # lecturer
    windows = []
    if rng.random() < 0.4:
        windows.append((end + 1, end + 12 + rng.random() * 10))
    if rng.random() < 0.15:
        windows.append((start + 30, start + 45))
    return windows


def build(rng):
    """Occupancy rows and the office assignment (pseudonym -> office)."""
    b = Builder(rng)
    offices = [room for room in room_ids(FACULTY_OFFICES) if not room.startswith("classroom-")]
    professors = {room: b.pseudonym() for room in offices}
    for day in range(DAYS):
        if day >= 5:
            continue                                 # weekend: the floor is empty
        windows = {}
        for room in offices:
            windows[room] = office_day(b, day, room, professors[room])
        if day == 1:
            windows["office-3"].append((660, 750))   # long airing on Tuesday
        for weekday, room, start, end, enrolment in CLASSES:
            if weekday == day:
                windows.setdefault(room, []).extend(
                    class_day(b, day, room, minute_of_day(start), minute_of_day(end), enrolment))
        for room, intervals in windows.items():
            b.windows(day, room, intervals)
    assignment = {pseudonym: room for room, pseudonym in professors.items()}
    return b.rows(), assignment


def capacity(room):
    if room == "head-office":
        return 5
    if room.startswith("classroom-"):
        return 40
    return 3


# Sensor malfunctions: for every sensor, each type is a Poisson process (exponential
# gaps between malfunctions, measured from the end of the previous one).
FAULT_TYPES = {
    # type:          (mean gap in hours, duration in minutes: lowest, highest)
    "sensor_spike":   (6.0, (1, 3)),         # every few hours, a minute or three
    "sensor_dropout": (7 * 24.0, (10, 180)), # about once a week, 10 min to 3 h
    "stuck_sensor":   (14 * 24.0, (45, 240)), # about once in two weeks, 45 min to 4 h
}


def poisson_faults(rng, fault_type, target, start, end):
    """Malfunctions of one type for one sensor between start and end."""
    mean_gap_h, (shortest, longest) = FAULT_TYPES[fault_type]
    faults = []
    t = start + timedelta(seconds=round(rng.expovariate(1 / mean_gap_h) * 3600))
    while t < end:
        stop = min(t + timedelta(minutes=rng.randint(shortest, longest)), end)
        faults.append({"type": fault_type, "target": target, "start": t, "end": stop})
        t = stop + timedelta(seconds=round(rng.expovariate(1 / mean_gap_h) * 3600))
    return faults


def build_faults(seed, rooms):
    """Every malfunction of the run, sorted by start. Each sensor and type has its own
    random stream, so the faults do not change the other Scenario files."""
    end = START + timedelta(days=DAYS)
    faults = []
    for room in rooms:
        for sensor in (f"{room}.th", f"{room}.aq"):
            for fault_type in FAULT_TYPES:
                rng = random.Random(f"{seed}:faults:{sensor}:{fault_type}")
                faults.extend(poisson_faults(rng, fault_type, sensor, START, end))
    faults.sort(key=lambda f: (f["start"], f["target"], f["type"]))
    return [{**f, "start": f["start"].isoformat(), "end": f["end"].isoformat()} for f in faults]


def write_csv(path, header, rows):
    lines = [MOCK_LINE, ",".join(header)] + [",".join(str(v) for v in row) for row in rows]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(data_dir=DEFAULT_DATA_DIR, scenario_id=SCENARIO_ID, seed=SEED):
    """Write the Scenario files; another seed gives another week of the same timetable."""
    folder = Path(data_dir) / "fixtures" / scenario_id
    folder.mkdir(parents=True, exist_ok=True)
    occupancy, assignment = build(random.Random(seed))

    rooms = room_ids(FACULTY_OFFICES)
    config = {
        "scenario_id": scenario_id,
        "start": START.isoformat(),
        "days": DAYS,
        "seed": seed,
        "attendance_rate": ATTENDANCE_RATE,
        "faculty_offices": FACULTY_OFFICES,
        "room_capacity": {room: capacity(room) for room in rooms},
        "office_assignment": assignment,
    }
    (folder / "config.yaml").write_text(
        MOCK_LINE + "\n" + yaml.safe_dump(config, sort_keys=False, allow_unicode=True),
        encoding="utf-8")

    timetable = [(room, at(day, minute_of_day(start)).isoformat(), at(day, minute_of_day(end)).isoformat(),
                  enrolment) for day, room, start, end, enrolment in CLASSES]
    write_csv(folder / "timetable.csv", ["classroom", "class_start", "class_end", "enrolment"], timetable)

    weather = []
    for hour_index in range(DAYS * 24 + 1):          # one row per hour, both ends included
        day = min(hour_index // 24, DAYS - 1)        # the last row (hour 24 of day 7) uses day 7
        hour = hour_index - 24 * day
        temperature = outdoor_temperature_c(day, hour)
        weather.append((
            (START + timedelta(hours=hour_index)).isoformat(),
            f"{temperature:.1f}",
            f"{relative_humidity_pct(OUTDOOR_HUMIDITY_G_KG, temperature):.1f}",
            f"{outdoor_pm25_ugm3(day, hour):.1f}",
        ))
    write_csv(folder / "weather.csv",
              ["time", "outdoor_temperature_c", "relative_humidity_pct", "outdoor_pm25_ugm3"], weather)

    write_csv(folder / "occupancy.csv", ["time", "room_id", "event", "role", "pseudonym", "count"], occupancy)

    faults = build_faults(seed, rooms)
    (folder / "faults.yaml").write_text(
        MOCK_LINE + "\n" + yaml.safe_dump({"faults": faults}, sort_keys=False, allow_unicode=True),
        encoding="utf-8")
    print(f"{folder}: config.yaml, timetable.csv, weather.csv, occupancy.csv ({len(occupancy)} events), "
          f"faults.yaml ({len(faults)} faults)")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--scenario-id", default=SCENARIO_ID)
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    args = parser.parse_args()
    main(args.data_dir, args.scenario_id, args.seed)
