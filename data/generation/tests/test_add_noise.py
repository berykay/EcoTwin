"""Run from data/generation:  python -m unittest discover -s tests"""

import csv
import tempfile
import unittest
from pathlib import Path

from add_noise import MEASURED, add_noise

HEADER = ["# schema_version: 1", "# run_id: base-test", "# scenario_id: mock-w46",
          "# seed: 4319", "# run_type: baseline"]
COLUMNS = ["step", "simulated_at", "room_id", "temperature_c", "relative_humidity_pct",
           "co2_ppm", "pm25_ugm3", "window_state", "ground_truth_headcount", "ac_state",
           "ac_setpoint_c", "ac_energy_wh", "vent_state", "vent_energy_wh",
           "purifier_state", "purifier_energy_wh"]


def write_log(folder):
    path = Path(folder) / "base-test.csv"
    with path.open("w", encoding="utf-8", newline="") as file:
        file.write("\n".join(HEADER) + "\n")
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(COLUMNS)
        for step in range(50):
            for room, vent in (("office-1", ""), ("classroom-1", "on")):
                writer.writerow([step, f"2026-11-09T00:{step + 1:02d}:00+03:00", room, "21.500", "40.00",
                                 "405.0", "0.20", "closed", 3, "on", "22.0", "10.000", vent,
                                 "5.000" if vent else "", "on", "0.667"])
    return path


class AddNoiseTests(unittest.TestCase):
    def test_output_keeps_the_log_and_adds_sensor_readings(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "measured.csv"
            self.assertEqual(add_noise(write_log(folder), out, seed=5), 100)
            lines = out.read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines[:5], HEADER)
        self.assertEqual(lines[5], "# noise_seed: 5")
        rows = list(csv.DictReader(lines[6:]))
        self.assertEqual(list(rows[0]), COLUMNS + MEASURED)
        for row in rows:
            self.assertRegex(row["measured_co2_ppm"], r"^\d+$")          # 1 ppm resolution
            self.assertGreaterEqual(int(row["measured_co2_ppm"]), 400)    # sensor range
            self.assertGreaterEqual(float(row["measured_pm25_ugm3"]), 0.0)
            self.assertRegex(row["measured_temperature_c"], r"^-?\d+\.\d$")

    def test_same_seed_same_file(self):
        with tempfile.TemporaryDirectory() as folder:
            log = write_log(folder)
            first, second = Path(folder) / "a.csv", Path(folder) / "b.csv"
            add_noise(log, first, seed=9)
            add_noise(log, second, seed=9)
            self.assertEqual(first.read_text(encoding="utf-8"), second.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
