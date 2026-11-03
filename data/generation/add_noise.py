"""Add sensor noise to the true values of an Evaluation Log (see sensor_noise.py).

    python add_noise.py ../generated/evaluation-logs/base-w46.csv
    python add_noise.py LOG.csv --seed 7 --out measured.csv

Writes data/generated/measured/<log name>.csv by default: every column of the
log (true values) plus measured_temperature_c, measured_relative_humidity_pct,
measured_co2_ppm and measured_pm25_ugm3. The same log and seed always give the
same file.
"""

import argparse
import csv
from pathlib import Path

import numpy as np

from gmm import SENSOR_LIMITS
from sensor_noise import QUANTITIES, RoomNoise, noise_parameters

DEFAULT_OUTPUT_DIR = Path(__file__).resolve().parent.parent / "generated" / "measured"
MEASURED = [f"measured_{q}" for q in QUANTITIES]


def room_state(row):
    """True values and context of one Evaluation Log row."""
    return {
        **{q: float(row[q]) for q in QUANTITIES},
        "occupied": int(row["ground_truth_headcount"]) > 0,
        "window_open": row["window_state"] == "open",
        "ac_on": row["ac_state"] == "on",
        "ventilation_on": row["vent_state"] == "on",     # empty in Rooms without one
    }


def reading(quantity, value):
    """Clip to the sensor range and round to its resolution (SDD Table 11)."""
    lowest, highest, decimals = SENSOR_LIMITS[quantity]
    return f"{min(max(value, lowest), highest):.{decimals}f}"


def add_noise(log_path, out_path, seed):
    """Read the Evaluation Log, write it with measured columns. Returns the row count."""
    with Path(log_path).open(encoding="utf-8", newline="") as file:
        lines = file.read().splitlines()
    header = [line for line in lines if line.startswith("#")]
    reader = csv.DictReader(line for line in lines if not line.startswith("#"))

    rng = np.random.default_rng(seed)
    noise_of_room = {}
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    rows = 0
    with out_path.open("w", encoding="utf-8", newline="") as file:
        for line in header:
            file.write(line + "\n")
        file.write(f"# noise_seed: {seed}\n")
        writer = csv.DictWriter(file, fieldnames=reader.fieldnames + MEASURED, lineterminator="\n")
        writer.writeheader()
        for row in reader:
            room = row["room_id"]
            if room not in noise_of_room:
                noise_of_room[room] = RoomNoise(noise_parameters(room), rng)
            state = room_state(row)
            noise = noise_of_room[room].next(state)
            for quantity, error in zip(QUANTITIES, noise):
                row[f"measured_{quantity}"] = reading(quantity, state[quantity] + error)
            writer.writerow(row)
            rows += 1
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("log", type=Path, help="Evaluation Log CSV")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out", type=Path, help="output CSV (default: data/generated/measured/<log name>)")
    args = parser.parse_args()
    out = args.out or DEFAULT_OUTPUT_DIR / args.log.name
    rows = add_noise(args.log, out, args.seed)
    print(f"{out}: {rows} rows")


if __name__ == "__main__":
    main()
