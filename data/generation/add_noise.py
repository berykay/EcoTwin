"""Turn the true values of an Evaluation Log into sensor readings.

    python add_noise.py ../generated/evaluation-logs/base-w46.csv
    python add_noise.py LOG.csv --seed 7 --out measured.csv

Uses the simulator's own sensor model (simulator/generators/sensors.py:
calibration offset + each Room's Gaussian-process noise), so readings made
here look exactly like the ones a Twin Run publishes. Writes
data/generated/measured/<log name>.csv by default: every column of the log
(true values) plus measured_temperature_c, measured_relative_humidity_pct,
measured_co2_ppm and measured_pm25_ugm3. The same log and seed always give the
same file; with the Scenario's seed the readings match those of a Twin Run.
"""

import argparse
import csv
import sys
from pathlib import Path

# The sensor model lives in the simulator; make its packages importable.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "simulator"))
from generators.sensors import QUANTITIES, RoomSensors  # noqa: E402

DEFAULT_OUTPUT_DIR = Path(__file__).resolve().parent.parent / "generated" / "measured"
MEASURED = [f"measured_{q}" for q in QUANTITIES]


def true_values(row):
    return {q: float(row[q]) for q in QUANTITIES}


def sensor_context(row):
    """What the sensor noise depends on, from one Evaluation Log row."""
    return {
        "occupied": int(row["ground_truth_headcount"]) > 0,
        "window_open": row["window_state"] == "open",
        "ac_on": row["ac_state"] == "on",
        "ventilation_on": row["vent_state"] == "on",     # empty in Rooms without one
    }


def add_noise(log_path, out_path, seed):
    """Read the Evaluation Log, write it with measured columns. Returns the row count."""
    with Path(log_path).open(encoding="utf-8", newline="") as file:
        lines = file.read().splitlines()
    header = [line for line in lines if line.startswith("#")]
    reader = csv.DictReader(line for line in lines if not line.startswith("#"))

    sensors = {}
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
            if room not in sensors:
                sensors[room] = RoomSensors(room, seed)
            for _, quantity, value in sensors[room].read(true_values(row), sensor_context(row)):
                row[f"measured_{quantity}"] = value
            writer.writerow(row)
            rows += 1
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("log", type=Path, help="Evaluation Log CSV")
    parser.add_argument("--seed", type=int, default=42, help="sensor seed (use the Scenario seed to match a Twin Run)")
    parser.add_argument("--out", type=Path, help="output CSV (default: data/generated/measured/<log name>)")
    args = parser.parse_args()
    out = args.out or DEFAULT_OUTPUT_DIR / args.log.name
    rows = add_noise(args.log, out, args.seed)
    print(f"{out}: {rows} rows")


if __name__ == "__main__":
    main()
