import json
import math
import unittest
import uuid
from dataclasses import replace
from datetime import datetime, timedelta, timezone

from generators.telemetry import TelemetryGenerator, decode_command
from models.room import RoomModel, equilibrium, step_state, validate_parameters
from scenarios.demo_v1 import (
    BACKEND_CO2_RANGE_PPM,
    BACKEND_TEMPERATURE_RANGE_C,
    DEMO_PARAMETERS,
    SIM_STEP_SECONDS,
)

START = datetime(2030, 1, 1, 9, 0, tzinfo=timezone.utc)


def fixed_clock():
    return START


def command(command_id, enabled):
    return json.dumps(
        {
            "schema_version": 1,
            "room_id": "demo-room",
            "command_id": command_id,
            "enabled": enabled,
        }
    ).encode()


class RoomModelTests(unittest.TestCase):
    def test_sequence_and_simulated_clock_follow_the_step(self):
        generator = TelemetryGenerator(run_id="run-for-test", now=fixed_clock)
        first = generator.advance()
        second = generator.advance()
        self.assertEqual((first["sequence"], second["sequence"]), (0, 1))
        self.assertEqual(first["run_id"], "run-for-test")
        self.assertEqual(datetime.fromisoformat(first["simulated_at"]), START + timedelta(seconds=SIM_STEP_SECONDS))
        self.assertEqual(
            datetime.fromisoformat(second["simulated_at"]) - datetime.fromisoformat(first["simulated_at"]),
            timedelta(seconds=SIM_STEP_SECONDS),
        )
        # A custom dt moves the clock by exactly that amount.
        third = generator.room.advance(dt_seconds=15)
        self.assertEqual(
            datetime.fromisoformat(third["simulated_at"]) - datetime.fromisoformat(second["simulated_at"]),
            timedelta(seconds=15),
        )

    def test_first_step_matches_the_closed_form_solution(self):
        # Hand-derived from the default parameters (see simulator/README.md):
        # fan off -> Q = 0.5 ACH * 240 m3 = 120 m3/h, G = 24 * 0.0052 L/s,
        # C_eq = 420 + G/Q * 1e6 = 4164 ppm, tau = 240 / 120 h = 7200 s.
        expected = 4164 + (1100 - 4164) * math.exp(-60 / 7200)
        room = RoomModel("run", now=fixed_clock)
        sample = room.advance()
        self.assertAlmostEqual(sample["co2_ppm"], round(expected, 1), places=6)
        self.assertGreater(sample["temperature_c"], DEMO_PARAMETERS.start_temperature_c)

    def test_documented_equilibria(self):
        off = equilibrium(DEMO_PARAMETERS, False)
        on = equilibrium(DEMO_PARAMETERS, True)
        self.assertAlmostEqual(off.co2_ppm, 4164, places=6)
        self.assertAlmostEqual(on.co2_ppm, 732, places=6)
        self.assertAlmostEqual(off.co2_time_constant_s, 7200, places=6)
        self.assertAlmostEqual(on.co2_time_constant_s, 600, places=6)
        self.assertAlmostEqual(off.temperature_c, 24.5, delta=0.05)
        self.assertAlmostEqual(on.temperature_c, 21.0, delta=0.05)
        # Ventilation must both clean the air and cool the room in this setup.
        self.assertLess(on.co2_ppm, off.co2_ppm)
        self.assertLess(on.temperature_c, off.temperature_c)

    def test_ventilation_effect_is_visible_within_a_few_samples(self):
        generator = TelemetryGenerator(run_id="run", now=fixed_clock)
        before = [generator.advance() for _ in range(5)]
        rises = [b["co2_ppm"] - a["co2_ppm"] for a, b in zip(before, before[1:])]
        self.assertTrue(all(delta > 15 for delta in rises), rises)

        generator.apply_command(command(str(uuid.uuid4()), True))
        after = [generator.advance() for _ in range(10)]
        values = [before[-1]["co2_ppm"]] + [row["co2_ppm"] for row in after]
        falls = [a - b for a, b in zip(values, values[1:])]
        self.assertTrue(all(delta > 0 for delta in falls), falls)
        self.assertGreater(falls[0], 30)
        # Ten simulated minutes with the fan on remove a clearly visible amount.
        self.assertGreater(values[0] - values[-1], 200)
        # The fall slows down as CO2 approaches the ventilated equilibrium.
        self.assertGreater(falls[0], falls[-1])

    def test_trajectories_converge_without_overshoot_and_stay_in_bounds(self):
        room = RoomModel("run", now=fixed_clock)
        off_rows = [room.advance() for _ in range(24 * 60)]
        off_eq = equilibrium(DEMO_PARAMETERS, False)
        co2 = [row["co2_ppm"] for row in off_rows]
        self.assertEqual(co2, sorted(co2))
        self.assertTrue(all(value <= off_eq.co2_ppm for value in co2))
        self.assertAlmostEqual(co2[-1], off_eq.co2_ppm, delta=1)
        self.assertAlmostEqual(off_rows[-1]["temperature_c"], off_eq.temperature_c, delta=0.01)

        room.apply_command("vent-on", True)
        on_rows = [room.advance() for _ in range(6 * 60)]
        on_eq = equilibrium(DEMO_PARAMETERS, True)
        co2 = [row["co2_ppm"] for row in on_rows]
        self.assertEqual(co2, sorted(co2, reverse=True))
        self.assertTrue(all(value >= on_eq.co2_ppm for value in co2))
        self.assertAlmostEqual(co2[-1], on_eq.co2_ppm, delta=1)

        co2_low, co2_high = BACKEND_CO2_RANGE_PPM
        temp_low, temp_high = BACKEND_TEMPERATURE_RANGE_C
        for row in off_rows + on_rows:
            self.assertTrue(co2_low <= row["co2_ppm"] <= co2_high)
            self.assertTrue(temp_low <= row["temperature_c"] <= temp_high)

    def test_result_does_not_depend_on_how_time_is_split(self):
        one = step_state(DEMO_PARAMETERS, 1500.0, 23.0, True, 60.0)
        state = (1500.0, 23.0)
        for _ in range(4):
            state = step_state(DEMO_PARAMETERS, *state, True, 15.0)
        self.assertAlmostEqual(one[0], state[0], places=9)
        self.assertAlmostEqual(one[1], state[1], places=9)
        with self.assertRaises(ValueError):
            step_state(DEMO_PARAMETERS, 1500.0, 23.0, True, 0)

    def test_same_start_and_commands_reproduce_the_same_run(self):
        ids = [str(uuid.UUID(int=n)) for n in range(1, 4)]
        plan = {3: (ids[0], True), 12: (ids[1], False), 20: (ids[2], True)}

        def run():
            generator = TelemetryGenerator(run_id="repeatable", now=fixed_clock)
            rows = []
            for step in range(30):
                if step in plan:
                    generator.apply_command(command(*plan[step]))
                rows.append(generator.advance())
            return rows

        self.assertEqual(run(), run())

    def test_command_takes_effect_from_the_next_sample(self):
        reference = RoomModel("a", now=fixed_clock)
        commanded = RoomModel("b", now=fixed_clock)
        reference.advance()
        commanded.advance()
        commanded.apply_command("vent-on", True)
        ref, cmd = reference.advance(), commanded.advance()
        self.assertFalse(ref["ventilation_on"])
        self.assertTrue(cmd["ventilation_on"])
        self.assertEqual(cmd["last_command_id"], "vent-on")
        self.assertLess(cmd["co2_ppm"], ref["co2_ppm"])

    def test_parameters_that_would_break_the_contract_are_rejected(self):
        validate_parameters(DEMO_PARAMETERS)
        with self.assertRaises(ValueError):
            RoomModel("run", params=replace(DEMO_PARAMETERS, demo_occupants=60))
        with self.assertRaises(ValueError):
            validate_parameters(replace(DEMO_PARAMETERS, infiltration_ach=0))
        with self.assertRaises(ValueError):
            validate_parameters(replace(DEMO_PARAMETERS, fan_heat_recovery=1.0))


class CommandTests(unittest.TestCase):
    def test_command_validation_and_idempotency(self):
        command_id = str(uuid.uuid4())
        valid = command(command_id, True)
        self.assertEqual(decode_command(valid), (command_id, True))
        self.assertEqual(decode_command(b"{"), None)
        self.assertEqual(decode_command(b"x" * 4097), None)
        self.assertEqual(decode_command(command("not-a-uuid", True)), None)
        self.assertEqual(decode_command(command(command_id, 1)), None)
        wrong_room = json.loads(valid)
        wrong_room["room_id"] = "another-room"
        self.assertEqual(decode_command(json.dumps(wrong_room).encode()), None)
        wrong_version = json.loads(valid)
        wrong_version["schema_version"] = True
        self.assertEqual(decode_command(json.dumps(wrong_version).encode()), None)

        generator = TelemetryGenerator(run_id="run")
        self.assertEqual(generator.apply_command(valid), "applied")
        self.assertEqual(generator.apply_command(valid), "duplicate")
        self.assertEqual(generator.room.last_command_id, command_id)
        self.assertEqual(generator.apply_command(command(command_id, False)), "conflict")
        self.assertTrue(generator.advance()["ventilation_on"])

    def test_repeating_the_same_setting_does_not_toggle(self):
        generator = TelemetryGenerator(run_id="run")
        generator.apply_command(command(str(uuid.uuid4()), True))
        generator.apply_command(command(str(uuid.uuid4()), True))
        self.assertTrue(generator.advance()["ventilation_on"])


if __name__ == "__main__":
    unittest.main()
