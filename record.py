"""Pack a Twin Run and a Baseline Run of the same week for the browser demo.

    python demo/record.py <twin run id> <baseline run id> <commands.json> <seen.csv>

Reads the two Evaluation Logs in data/generated/evaluation-logs/ and the twin's
commands (all pages of GET /api/recommendations as one JSON list) and what the
twin knew (step, room_id, headcount, temperature_c, co2_ppm: its occupancy
estimate and the sensor readings, from the database), and writes demo/week.bin
and demo/week.json. The page needs nothing else: no server, no
database. Standard library only.

week.bin is gzip. Per step (simulated minute) and room, in the order of `rooms`:
headcount, then for each run temperature ((°C - 5) * 10), CO2 (ppm / 10) and the
devices (bits: 1 air conditioner, 2 ventilation, 4 purifier, 8 window open), and
last what the twin knew: headcount estimate, temperature, CO2 (255: nothing yet).
One byte each, one block of steps x rooms after the other.
"""

import csv
import gzip
import json
import sys
from pathlib import Path

DEMO = Path(__file__).resolve().parent
LOGS = DEMO.parent / "data" / "generated" / "evaluation-logs"
ROOMS = ["head-office", *(f"office-{n}" for n in range(1, 7)), "classroom-1", "classroom-2"]
COMFORT_C, CO2_PPM, PM25 = (20.0, 24.0), 1000.0, 15.0  # limits of the URD


def byte(value):
    return max(0, min(255, round(value)))


def read(run_id):
    """The rows of a log as {(step, room): row}, and the number of steps."""
    with open(LOGS / f"{run_id}.csv", encoding="utf-8", newline="") as handle:
        rows = {(int(r["step"]), r["room_id"]): r
                for r in csv.DictReader(line for line in handle if not line.startswith("#"))}
    steps = len(rows) // len(ROOMS)
    if len(rows) != steps * len(ROOMS):
        raise SystemExit(f"{run_id}: a room is missing in some steps")
    return rows, steps


def pack(rows, steps):
    keys = [(step, room) for step in range(steps) for room in ROOMS]
    on = lambda row, name: row[name] == "on"
    blocks = [
        bytes(byte((float(rows[k]["temperature_c"]) - 5) * 10) for k in keys),
        bytes(byte(float(rows[k]["co2_ppm"]) / 10) for k in keys),
        bytes(on(rows[k], "ac_state") | on(rows[k], "vent_state") << 1 | on(rows[k], "purifier_state") << 2
              | (rows[k]["window_state"] == "open") << 3 for k in keys),
    ]
    energy, total, wh = [], 0.0, 0.0  # Wh used up to the end of every step
    occupied = good = 0
    for step in range(steps):
        for room in ROOMS:
            row = rows[step, room]
            wh = sum(float(row[c] or 0) for c in ("ac_energy_wh", "vent_energy_wh", "purifier_energy_wh"))
            total += wh
            if int(row["ground_truth_headcount"]) > 0:
                occupied += 1
                good += COMFORT_C[0] <= float(row["temperature_c"]) <= COMFORT_C[1]
        energy.append(round(total))
    return b"".join(blocks), energy, round(100 * good / occupied, 1)


def knew(path, steps):
    """The twin's own view as blocks; a missing reading keeps the last one, as on its dashboard."""
    with open(path, encoding="utf-8", newline="") as handle:
        rows = {(int(r["step"]), r["room_id"]): r for r in csv.DictReader(handle)}
    scale = {"headcount": lambda v: byte(float(v)), "temperature_c": lambda v: byte((float(v) - 5) * 10),
             "co2_ppm": lambda v: byte(float(v) / 10)}
    blocks = {name: bytearray() for name in scale}
    for name, block in blocks.items():
        last = dict.fromkeys(ROOMS, 255)
        for step in range(steps):
            for room in ROOMS:
                value = rows.get((step, room), {}).get(name)
                if value not in (None, ""):
                    last[room] = min(254, scale[name](value))
                block.append(last[room])
    return bytes(b"".join(blocks.values())), bytes(blocks["headcount"])


def main():
    twin_id, baseline_id, commands, seen = sys.argv[1:]
    (twin, steps), (baseline, other) = read(twin_id), read(baseline_id)
    steps = min(steps, other)
    people = bytes(int(twin[step, room]["ground_truth_headcount"]) for step in range(steps) for room in ROOMS)
    if people != bytes(int(baseline[step, room]["ground_truth_headcount"]) for step in range(steps) for room in ROOMS):
        raise SystemExit("the two runs do not have the same people")
    twin_blocks, twin_energy, twin_comfort = pack(twin, steps)
    base_blocks, base_energy, base_comfort = pack(baseline, steps)
    items = json.loads(Path(commands).read_text(encoding="utf-8"))
    known, guess = knew(seen, steps)
    big = [i for i in range(len(people)) if people[i] and ROOMS[i % len(ROOMS)].startswith("classroom")]
    near = round(100 * sum(abs(people[i] - guess[i]) <= 2 for i in big) / len(big))
    decisions = [[i["step"], ROOMS.index(i["room_id"]), i["actuator_id"].rsplit(".", 1)[1],
                  int(i["operating_state"] == "on"), i["reason_code"]] for i in items
                 if i["step"] < steps and not i["actuator_id"].endswith(".purifier")]  # too many to follow
    (DEMO / "week.bin").write_bytes(gzip.compress(people + twin_blocks + base_blocks + known, 9, mtime=0))
    (DEMO / "week.json").write_text(json.dumps({
        "start": twin[0, ROOMS[0]]["simulated_at"][:10], "steps": steps, "rooms": ROOMS,
        "energy_wh": {"on": twin_energy, "off": base_energy},
        "comfort_pct": {"on": twin_comfort, "off": base_comfort}, "near_pct": near, "decisions": decisions,
    }, separators=(",", ":")), encoding="utf-8")
    saved = 100 * (1 - twin_energy[-1] / base_energy[-1])
    print(f"{steps} steps, {twin_energy[-1] / 1000:.1f} of {base_energy[-1] / 1000:.1f} kWh ({saved:.1f} % saved), "
          f"comfort {twin_comfort} / {base_comfort} %, {len(decisions)} decisions, classrooms within 2 people {near} %")


if __name__ == "__main__":
    main()
