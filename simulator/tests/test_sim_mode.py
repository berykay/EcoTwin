import os
import subprocess
import sys
import unittest
from pathlib import Path

from main import read_mode, read_start_at

SIMULATOR_DIR = Path(__file__).resolve().parents[1]


def run_main(sim_mode):
    env = dict(os.environ, SIM_MODE=sim_mode, MQTT_HOST="127.0.0.1", MQTT_PORT="1",
               SIM_CONNECT_TIMEOUT="1")
    return subprocess.run(
        [sys.executable, "main.py"], cwd=SIMULATOR_DIR, env=env,
        capture_output=True, text=True, timeout=30,
    )


class SimModeTests(unittest.TestCase):
    def test_demo_is_the_default(self):
        self.assertEqual(read_mode(None), "demo")
        self.assertEqual(read_mode(""), "demo")
        self.assertEqual(read_mode(" Demo "), "demo")

    def test_v1_is_accepted(self):
        self.assertEqual(read_mode("v1"), "v1")
        self.assertEqual(read_mode("V1"), "v1")

    def test_start_at_is_a_step_of_the_first_day(self):
        self.assertEqual(read_start_at("00:00"), 0)
        self.assertEqual(read_start_at("07:30"), 450)
        for bad in ("7.30", "24:00", "noon"):
            with self.assertRaises(ValueError):
                read_start_at(bad)

    def test_unknown_mode_is_rejected(self):
        with self.assertRaises(ValueError):
            read_mode("v2")

    def test_v1_without_broker_exits_with_an_error(self):
        result = run_main("v1")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("could not connect to the MQTT broker", result.stderr)

    def test_unknown_mode_exits_with_an_error(self):
        result = run_main("v2")
        self.assertEqual(result.returncode, 2)
        self.assertIn("SIM_MODE must be one of demo, v1", result.stderr)


if __name__ == "__main__":
    unittest.main()
