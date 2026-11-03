"""Tests of the floor physics, the Scenario loader and the Baseline Run.

Run from simulator/:  python -m unittest discover -s tests
"""

import csv
import shutil
import tempfile
import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

from generators.evaluation_log import COLUMNS
from models import floor
from models.air import co2_step, humidity_ratio_g_kg, pm25_step, relative_humidity_pct
from models.baseline import manual_device_states
from models.thermal import ac_heat_w, thermal_step
from scenarios import defaults as d
from scenarios.loader import OccupancyEvent, ScenarioError, load_scenario, weather_at
from tools.run_baseline import run_baseline

ANKARA = timezone(timedelta(hours=3))
OFFICE = d.FACULTY_OFFICE
CLASSROOM = d.CLASSROOM


class AirTests(unittest.TestCase):
    def test_result_does_not_depend_on_step_size(self):
        one = co2_step(800.0, 210, 0.1, 30, 60)
        two = co2_step(co2_step(800.0, 210, 0.1, 30, 30), 210, 0.1, 30, 30)
        self.assertAlmostEqual(one, two, places=9)

    def test_co2_settles_at_the_mass_balance(self):
        people, flow = 30, 0.35
        expected = d.OUTDOOR_CO2_PPM + people * d.CO2_PER_PERSON_M3_S / flow * 1e6
        self.assertAlmostEqual(co2_step(420.0, 210, flow, people, 1e6), expected, places=6)

    def test_purifier_lowers_pm25(self):
        flows = {"infiltration": 0.02, "window": 0.0, "ventilation": 0.0}
        without = pm25_step(30.0, 45, flows, 30.0, 1, 15, False, 1e6)
        with_purifier = pm25_step(30.0, 45, flows, 30.0, 1, 15, True, 1e6)
        self.assertLess(with_purifier, without)

    def test_relative_humidity_round_trip(self):
        ratio = humidity_ratio_g_kg(45.0, 22.0)
        self.assertAlmostEqual(relative_humidity_pct(ratio, 22.0), 45.0, places=9)


class ThermalTests(unittest.TestCase):
    def test_result_does_not_depend_on_step_size(self):
        one = thermal_step(18.0, 17.0, OFFICE, 5.0, 40.0, 500.0, 60)
        half = thermal_step(18.0, 17.0, OFFICE, 5.0, 40.0, 500.0, 30)
        two = thermal_step(*half, OFFICE, 5.0, 40.0, 500.0, 30)
        self.assertAlmostEqual(one[0], two[0], places=9)
        self.assertAlmostEqual(one[1], two[1], places=9)

    def test_without_heat_the_room_settles_between_outdoor_and_core(self):
        air, mass = thermal_step(22.0, 22.0, OFFICE, 5.0, 40.0, 0.0, 1e7)
        self.assertTrue(5.0 < air < mass < d.CORE_TEMPERATURE_C)

    def test_ac_reaches_the_setpoint_within_capacity(self):
        heat = ac_heat_w(21.8, 21.0, OFFICE, 5.0, 40.0, 75.0, 22.0, 60)
        self.assertLess(abs(heat), OFFICE.ac_capacity_w)
        air, _ = thermal_step(21.8, 21.0, OFFICE, 5.0, 40.0, 75.0 + heat, 60)
        self.assertAlmostEqual(air, 22.0, places=6)

    def test_ac_is_limited_to_its_capacity(self):
        self.assertEqual(ac_heat_w(10.0, 10.0, OFFICE, 0.0, 40.0, 0.0, 22.0, 60), OFFICE.ac_capacity_w)
        self.assertEqual(ac_heat_w(35.0, 35.0, OFFICE, 35.0, 40.0, 0.0, 22.0, 60), -OFFICE.ac_capacity_w)


class ManualBehaviourTests(unittest.TestCase):
    MONDAY = datetime(2026, 11, 9, tzinfo=ANKARA)

    def states(self, days, hour, minute=0, has_ventilation=True):
        time = self.MONDAY + timedelta(days=days, hours=hour, minutes=minute)
        return manual_device_states(time, has_ventilation)

    def test_weekday_working_hours(self):
        self.assertFalse(self.states(0, 7, 59).ac_on)
        on = self.states(0, 8)
        self.assertTrue(on.ac_on and on.vent_on and on.purifier_on)
        self.assertEqual(on.ac_setpoint_c, 22.0)
        self.assertTrue(self.states(4, 17, 59).ac_on)
        self.assertFalse(self.states(4, 18).ac_on)

    def test_weekend_and_rooms_without_ventilation(self):
        self.assertFalse(self.states(5, 10).ac_on)    # Saturday
        self.assertFalse(self.states(0, 10, has_ventilation=False).vent_on)


class ScenarioTests(unittest.TestCase):
    def setUp(self):
        self.scenario = load_scenario("mock-w46")

    def copy_of_mock(self):
        """Copy of the mock Scenario in a temporary data folder; returns (data_dir, scenario_dir)."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        data_dir = Path(folder.name)
        target = data_dir / "fixtures" / "mock-w46"
        shutil.copytree(Path(__file__).resolve().parents[2] / "data" / "fixtures" / "mock-w46", target)
        return data_dir, target

    def test_mock_scenario_loads(self):
        s = self.scenario
        self.assertEqual(len(s.room_ids), 9)
        self.assertEqual(s.steps, 7 * 1440)
        self.assertEqual(len(s.timetable), 15)
        times = [e.time for e in s.occupancy]
        self.assertEqual(times, sorted(times))

    def test_weather_is_interpolated_linearly(self):
        first, second = self.scenario.weather[0], self.scenario.weather[1]
        middle = weather_at(self.scenario, first.time + (second.time - first.time) / 2)
        self.assertAlmostEqual(middle.temperature_c, (first.temperature_c + second.temperature_c) / 2)

    def test_errors_name_file_and_line(self):
        data_dir, folder = self.copy_of_mock()
        path = folder / "occupancy.csv"
        lines = path.read_text(encoding="utf-8").splitlines()
        index = next(i for i, line in enumerate(lines) if ",arrive," in line)
        lines[index] = lines[index].replace(",arrive,", ",dance,")
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        with self.assertRaisesRegex(ScenarioError, rf"occupancy\.csv:{index + 1}: unknown event 'dance'"):
            load_scenario("mock-w46", data_dir)

    def test_negative_headcount_is_rejected(self):
        data_dir, folder = self.copy_of_mock()
        path = folder / "occupancy.csv"
        with path.open("a", encoding="utf-8") as file:
            file.write("2026-11-15T23:00:00+03:00,office-1,leave,,,5\n")
        with self.assertRaisesRegex(ScenarioError, "would become negative"):
            load_scenario("mock-w46", data_dir)

    def test_missing_file_is_reported(self):
        data_dir, folder = self.copy_of_mock()
        (folder / "weather.csv").unlink()
        with self.assertRaisesRegex(ScenarioError, r"weather\.csv: file missing"):
            load_scenario("mock-w46", data_dir)


class OccupancyTests(unittest.TestCase):
    def test_events_inside_a_step_count_for_that_step(self):
        scenario = load_scenario("mock-w46")
        start = scenario.start
        events = [
            OccupancyEvent(start + timedelta(seconds=90), "office-1", "arrive", None, None, 2),
            OccupancyEvent(start + timedelta(seconds=120), "office-1", "window_open", None, None, None),
            OccupancyEvent(start + timedelta(seconds=300), "office-1", "leave", None, None, 2),
        ]
        headcount, window = floor.occupancy_per_step(replace(scenario, occupancy=events, days=1))
        self.assertEqual(headcount["office-1"][:6], [0, 2, 2, 2, 2, 0])
        self.assertEqual(window["office-1"][:3], [False, False, True])
        self.assertEqual(headcount["office-2"][1], 0)


class BaselineRunTests(unittest.TestCase):
    STEPS = 1440   # one day (Monday) keeps the test fast

    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        scenario = load_scenario("mock-w46")
        cls.paths = []
        for run_id in ("base-a", "base-b"):
            path = Path(cls.folder.name) / f"{run_id}.csv"
            run_baseline(scenario, run_id, path, steps=cls.STEPS)
            cls.paths.append(path)
        with cls.paths[0].open(encoding="utf-8") as file:
            lines = file.read().splitlines()
        cls.header = lines[:5]
        cls.rows = list(csv.DictReader(lines[5:]))

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def test_two_runs_are_identical_except_run_id(self):
        first, second = (p.read_text(encoding="utf-8").splitlines() for p in self.paths)
        self.assertEqual(first[1], "# run_id: base-a")
        self.assertEqual(second[1], "# run_id: base-b")
        self.assertEqual(first[:1] + first[2:], second[:1] + second[2:])

    def test_log_format(self):
        self.assertEqual(self.header[0], "# schema_version: 1")
        self.assertEqual(self.header[4], "# run_type: baseline")
        self.assertEqual(list(self.rows[0]), COLUMNS)
        self.assertEqual(len(self.rows), 9 * self.STEPS)
        first = self.rows[0]
        self.assertEqual(first["simulated_at"], "2026-11-09T00:01:00+03:00")
        self.assertRegex(first["temperature_c"], r"^-?\d+\.\d{3}$")
        self.assertRegex(first["relative_humidity_pct"], r"^\d+\.\d{2}$")
        self.assertRegex(first["co2_ppm"], r"^\d+\.\d$")
        self.assertRegex(first["pm25_ugm3"], r"^\d+\.\d{2}$")
        offices = [r for r in self.rows if r["room_id"].startswith("office-")]
        self.assertTrue(all(r["vent_state"] == "" and r["vent_energy_wh"] == "" for r in offices))
        classrooms = [r for r in self.rows if r["room_id"].startswith("classroom-")]
        self.assertTrue(all(r["vent_state"] in ("on", "standby") for r in classrooms))

    def test_values_are_plausible(self):
        for row in self.rows:
            self.assertTrue(400 <= float(row["co2_ppm"]) < 2500, row)
            self.assertTrue(0 <= float(row["pm25_ugm3"]) < 200, row)
            self.assertTrue(0 < float(row["relative_humidity_pct"]) <= 100, row)
            self.assertGreaterEqual(int(row["ground_truth_headcount"]), 0)

    def test_air_conditioners_hold_the_room_during_working_hours(self):
        for row in self.rows:
            hour = int(row["simulated_at"][11:13])
            if 10 <= hour < 18:
                self.assertTrue(20.0 <= float(row["temperature_c"]) <= 24.0, row)
                self.assertGreater(float(row["ac_energy_wh"]), 0, row)

    def test_no_energy_outside_working_hours(self):
        for row in self.rows:
            hour = int(row["simulated_at"][11:13])
            if hour < 8 or (hour >= 18 and row["simulated_at"][14:16] != "00"):
                self.assertEqual(float(row["ac_energy_wh"]), 0.0, row)
                self.assertEqual(float(row["purifier_energy_wh"]), 0.0, row)

    def test_people_raise_co2(self):
        busy = [float(r["co2_ppm"]) for r in self.rows
                if r["room_id"] == "classroom-1" and int(r["ground_truth_headcount"]) > 20]
        self.assertTrue(busy)
        self.assertGreater(max(busy), 600)


if __name__ == "__main__":
    unittest.main()
