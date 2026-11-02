"""Generate synthetic sensor data for every Room from its Gaussian mixture.

    python generate.py                      # 5000 samples per Room -> data/generated/
    python generate.py --samples 200 --seed 7
    python generate.py --summary            # comfort score at every Component mean

Writes one CSV per Room (<room_id>.csv). The same seed always gives the same data.
"""

import argparse
import csv
from pathlib import Path

import numpy as np

import gmm
from comfort import comfort_score
from rooms import ROOMS, VARIABLES

DEFAULT_OUTPUT = Path(__file__).resolve().parent.parent / "generated"
COLUMNS = ["room_id", "component", "season", *VARIABLES, "comfort_score"]


def room_rows(room_id, components, count, rng):
    """Sample one Room and add the comfort score to every row."""
    picks, values = gmm.sample(components, count, rng)
    rows = []
    for index, row_values in zip(picks, values):
        component = components[index]
        readings = dict(zip(VARIABLES, row_values.tolist()))
        rows.append({
            "room_id": room_id,
            "component": component.name,
            "season": component.season,
            **readings,
            "comfort_score": round(comfort_score(**readings), 1),
        })
    return rows


def write_csv(path, rows):
    with path.open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=COLUMNS)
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
            intended = "comfortable" if c.comfortable else "uncomfortable"
            score = comfort_score(**c.mean)
            print(f"{room_id:<12} {c.name:<26} {intended:<13} {c.weight / total:>6.2f} {score:>6.1f}")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--samples", type=int, default=5000, help="samples per Room")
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
    for room_id, components in ROOMS.items():
        rows = room_rows(room_id, components, args.samples, rng)
        path = args.out / f"{room_id}.csv"
        write_csv(path, rows)
        print(f"{path}: {len(rows)} rows")


if __name__ == "__main__":
    main()
