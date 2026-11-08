import random
import unittest

from generators.sensors import QUANTITIES, SPECS, EnergyMeter, RoomMeters, RoomSensors

TRUE = {"temperature_c": 21.37, "relative_humidity_pct": 41.22, "co2_ppm": 812.6, "pm25_ugm3": 7.31}


class SensorTests(unittest.TestCase):
    def test_readings_follow_resolution_and_order(self):
        samples = RoomSensors("classroom-1", seed=4319).read(TRUE)
        self.assertEqual([q for _, q, _ in samples], list(QUANTITIES))
        self.assertEqual([s for s, _, _ in samples],
                         ["classroom-1.th", "classroom-1.th", "classroom-1.aq", "classroom-1.aq"])
        values = {q: v for _, q, v in samples}
        self.assertIsInstance(values["co2_ppm"], int)
        for quantity in ("temperature_c", "relative_humidity_pct", "pm25_ugm3"):
            self.assertEqual(values[quantity], round(values[quantity], 1))

    def test_readings_are_clipped_to_the_measuring_range(self):
        sensors = RoomSensors("office-1", seed=1)
        for _ in range(50):
            values = {q: v for _, q, v in sensors.read(
                {"temperature_c": 200.0, "relative_humidity_pct": -5.0, "co2_ppm": 300.0, "pm25_ugm3": 2000.0})}
            self.assertEqual(values["temperature_c"], 125.0)
            self.assertEqual(values["relative_humidity_pct"], 0.0)
            self.assertEqual(values["co2_ppm"], 400)
            self.assertEqual(values["pm25_ugm3"], 1000.0)

    def test_error_without_noise_stays_within_half_the_accuracy(self):
        rng = random.Random(7)
        for seed in range(30):
            sensors = RoomSensors(f"office-{seed % 6 + 1}", seed, noise_scale=0.0)
            for _ in range(20):
                true = {"temperature_c": rng.uniform(10, 30), "relative_humidity_pct": rng.uniform(20, 70),
                        "co2_ppm": rng.uniform(450, 2000), "pm25_ugm3": rng.uniform(0, 150)}
                for _, quantity, value in sensors.read(true):
                    spec = SPECS[quantity]
                    limit = spec.accuracy(true[quantity]) / 2 + 0.5 * 10 ** -spec.decimals + 1e-9
                    self.assertLessEqual(abs(value - true[quantity]), limit, (seed, quantity))

    def test_offset_is_fixed_and_noise_averages_out(self):
        sensors = RoomSensors("classroom-2", seed=11)
        readings = [dict((q, v) for _, q, v in sensors.read(TRUE)) for _ in range(4000)]
        for quantity in QUANTITIES:
            spec = SPECS[quantity]
            mean = sum(r[quantity] for r in readings) / len(readings)
            expected = TRUE[quantity] + sensors.offset_share[quantity] * spec.accuracy(TRUE[quantity])
            self.assertAlmostEqual(mean, expected, delta=spec.noise_sd / 5 + 0.5 * 10 ** -spec.decimals)

    def test_same_seed_same_readings_whatever_the_room_order(self):
        def run(seed, rooms):
            sensors = {room: RoomSensors(room, seed) for room in rooms}
            return [sensors["office-2"].read(TRUE) for _ in range(10)]

        self.assertEqual(run(5, ["office-1", "office-2"]), run(5, ["office-2", "classroom-1", "office-1"]))
        self.assertNotEqual(run(5, ["office-2"]), run(6, ["office-2"]))

    def test_offsets_differ_between_sensors(self):
        offsets = {(room, q): RoomSensors(room, 3).offset_share[q]
                   for room in ("office-1", "office-2", "classroom-1") for q in QUANTITIES}
        self.assertEqual(len(set(offsets.values())), len(offsets))
        self.assertTrue(all(-0.5 <= v <= 0.5 for v in offsets.values()))


class EnergyMeterTests(unittest.TestCase):
    def test_small_steps_add_up_to_the_true_energy_within_one_percent(self):
        meter = EnergyMeter(gain=1.004)
        true_per_step = 40 / 60          # a 40 W purifier for one minute
        reported = [meter.read(true_per_step) for _ in range(1440)]
        self.assertTrue(all(isinstance(r, int) and r in (0, 1) for r in reported))
        total_true = true_per_step * 1440
        self.assertLessEqual(abs(sum(reported) - total_true), 0.01 * total_true + 1)

    def test_room_meters_keep_missing_devices_and_stay_within_class_1(self):
        meters = RoomMeters("office-1", seed=4319)
        self.assertTrue(all(abs(m.gain - 1) <= 0.005 for m in meters.meters.values()))
        totals = {"ac": 0, "purifier": 0}
        for _ in range(600):
            reading = meters.read({"ac": 25.3, "vent": None, "purifier": 0.667})
            self.assertIsNone(reading["vent"])
            for kind in totals:
                totals[kind] += reading[kind]
        self.assertLessEqual(abs(totals["ac"] - 25.3 * 600), 0.01 * 25.3 * 600 + 1)
        self.assertLessEqual(abs(totals["purifier"] - 0.667 * 600), 0.01 * 0.667 * 600 + 1)

    def test_meters_are_deterministic(self):
        self.assertEqual(RoomMeters("classroom-1", 9).meters["ac"].gain,
                         RoomMeters("classroom-1", 9).meters["ac"].gain)


if __name__ == "__main__":
    unittest.main()
