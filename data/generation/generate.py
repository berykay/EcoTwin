"""Generate synthetic sensor data for every Room from its Gaussian mixture.

    python generate.py                                # time series: 12 weeks, 1 min steps
    python generate.py --weeks 8 --step-minutes 5 --seed 7
    python generate.py --independent --samples 5000   # independent samples, no time
    python generate.py --summary                      # comfort score at every Component mean

Writes one CSV per Room (<room_id>.csv). The same seed always gives the same data.
"""

import argparse
import csv
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

import gmm
import timeseries
from comfort import comfort_score
from rooms import ROOMS, VARIABLES

DEFAULT_OUTPUT = Path(__file__).resolve().parent.parent / "generated"
SAMPLE_COLUMNS = ["room_id", "component", "season", *VARIABLES, "comfort_score"]
SERIES_COLUMNS = ["step", "simulated_at", "room_id", "season", "regime",
                  *VARIABLES, "comfort_score"]
# A Monday at midnight, Ankara time. Seasons do not follow this date.
# Must be midnight: timeseries.py counts the night hours from step 0.
START_TIME = datetime(2026, 1, 5, tzinfo=timezone(timedelta(hours=3)))


def scored(values):
    """Sensor values of one row as a dict, plus its comfort score."""
    readings = dict(zip(VARIABLES, values.tolist()))
    return {**readings, "comfort_score": round(comfort_score(**readings), 1)}


def sample_rows(room_id, components, count, rng):
    """Independent samples of one Room."""
    picks, values = gmm.sample(components, count, rng)
    return [
        {"room_id": room_id, "component": components[i].name,
         "season": components[i].season, **scored(row)}
        for i, row in zip(picks, values)
    ]


def series_rows(room_id, components, seasons, mix, step_minutes, rng):
    """Time series of one Room; `seasons` and `mix` come from timeseries.season_plan."""
    regimes, values = timeseries.simulate_room(components, mix, step_minutes, rng)
    rows = []
    for step, (regime, row) in enumerate(zip(regimes, values)):
        simulated_at = START_TIME + timedelta(minutes=step * step_minutes)
        rows.append({"step": step, "simulated_at": simulated_at.isoformat(),
                     "room_id": room_id, "season": seasons[step],
                     "regime": components[regime].name, **scored(row)})
    return rows


def write_csv(path, rows, columns):
    with path.open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            # "g" drops the ".0" of whole numbers such as CO2.
            writer.writerow({key: f"{value:g}" if isinstance(value, float) else value
                             for key, value in row.items()})


def print_summary():
    """Comfort score at each Component mean, to help tune rooms.py by hand."""
    print(f"{'room':<12} {'component':<26} {'intended':<13} {'weight':>6} {'score':>6}")
    for room_id, components in ROOMS.items():
        total = sum(c.weight for c in components)
        for c in components:
            if not c.occupied:
                intended = "empty"
            else:
                intended = "comfortable" if c.comfortable else "uncomfortable"
            score = comfort_score(**c.mean)
            print(f"{room_id:<12} {c.name:<26} {intended:<13} {c.weight / total:>6.2f} {score:>6.1f}")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--weeks", type=int, default=12, help="length of the time series")
    parser.add_argument("--step-minutes", type=int, default=1)
    parser.add_argument("--independent", action="store_true",
                        help="independent samples instead of a time series")
    parser.add_argument("--samples", type=int, default=5000,
                        help="samples per Room with --independent")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--summary", action="store_true",
                        help="print the comfort score of every Component mean and exit")
    args = parser.parse_args()

    if args.summary:
        print_summary()
        return

    rng = np.random.default_rng(args.seed)
    args.out.mkdir(parents=True, exist_ok=True)

    if not args.independent:
        steps = args.weeks * 7 * 24 * 60 // args.step_minutes
        # One season plan for the whole floor: all rooms share the weather.
        seasons, mix = timeseries.season_plan(steps, args.step_minutes, rng)

    for room_id, components in ROOMS.items():
        if args.independent:
            rows = sample_rows(room_id, components, args.samples, rng)
            columns = SAMPLE_COLUMNS
        else:
            rows = series_rows(room_id, components, seasons, mix, args.step_minutes, rng)
            columns = SERIES_COLUMNS
        path = args.out / f"{room_id}.csv"
        write_csv(path, rows, columns)
        print(f"{path}: {len(rows)} rows")


if __name__ == "__main__":
    main()
