"""Simulated sensors of SDD Table 11 and the energy meters (UR-SM-14 to UR-SM-17, UR-SM-19).

Only these readings leave the simulator (IF-01, IF-02); the true values of the
physics go to the Evaluation Log alone. A sensor reading is

    reading = round(clip(true + offset + noise, range), resolution)

- offset: the calibration error of that sensor. It stays fixed during a run and
  lies within half of the datasheet accuracy at the true value (the accuracy of
  the CO2 and PM2.5 sensors grows with the reading).
- noise: small, white, zero-mean.

An energy meter (class 1) has a fixed gain error within half of its 1 %
accuracy. It adds the energy of every step to a register and reports how many
whole Wh the register advanced, so the reported steps add up to the register
although a single step may use less than 1 Wh.

The window contact reports the Window State without error (SDD Table 11). All
random numbers derive from the Scenario seed and the sensor id, so the same
Scenario gives the same readings in every run (UR-SM-09), whatever the order of
the Rooms.
"""

import random
from dataclasses import dataclass

QUANTITIES = ("temperature_c", "relative_humidity_pct", "co2_ppm", "pm25_ugm3")
ACTUATOR_KINDS = ("ac", "vent", "purifier")


def _co2_accuracy(ppm):
    # SCD41: +-(50 ppm + 2.5 % of reading) up to 1000 ppm, +-(50 ppm + 3 %) above.
    return 50.0 + (0.025 if ppm <= 1000 else 0.03) * ppm


def _pm25_accuracy(ugm3):
    # SPS30: +-10 ug/m3 up to 100 ug/m3, +-10 % above.
    return 10.0 if ugm3 <= 100 else 0.1 * ugm3


@dataclass(frozen=True)
class SensorSpec:
    """One quantity of SDD Table 11."""

    sensor: str        # sensor id suffix: th (SHT40) or aq (SCD41, SPS30)
    low: float         # measuring range
    high: float
    decimals: int      # resolution 10^-decimals
    accuracy: object   # function of the true value -> +- accuracy
    noise_sd: float    # standard deviation of the white noise


SPECS = {
    "temperature_c": SensorSpec("th", -40.0, 125.0, 1, lambda v: 0.2, 0.06),
    "relative_humidity_pct": SensorSpec("th", 0.0, 100.0, 1, lambda v: 1.8, 0.3),
    "co2_ppm": SensorSpec("aq", 400.0, 5000.0, 0, _co2_accuracy, 8.0),
    "pm25_ugm3": SensorSpec("aq", 0.0, 1000.0, 1, _pm25_accuracy, 0.5),
}

METER_ACCURACY = 0.01      # class 1


def _rng(seed, *parts):
    # Seeding with a text is stable across processes and Python versions 3.2+.
    return random.Random(":".join(str(p) for p in (seed,) + parts))


def _quantize(value, spec):
    value = min(spec.high, max(spec.low, value))
    return int(round(value)) if spec.decimals == 0 else round(value, spec.decimals)


class RoomSensors:
    """The temperature/humidity sensor (<room>.th) and the air-quality sensor (<room>.aq) of a Room."""

    def __init__(self, room_id, seed, noise_scale=1.0):
        self.room_id = room_id
        self._noise_scale = noise_scale
        # Offset of each quantity as a share of its accuracy, within -0.5 .. 0.5.
        self.offset_share = {q: _rng(seed, "offset", room_id, q).uniform(-0.5, 0.5)
                             for q in QUANTITIES}
        self._noise = _rng(seed, "noise", room_id)

    def read(self, true_values):
        """Readings for one step as (sensor_id, quantity, value), in the order of QUANTITIES.

        true_values: quantity -> true value at the end of the step.
        """
        samples = []
        for quantity in QUANTITIES:
            spec = SPECS[quantity]
            true = true_values[quantity]
            value = (true + self.offset_share[quantity] * spec.accuracy(true)
                     + self._noise.gauss(0.0, spec.noise_sd * self._noise_scale))
            samples.append((f"{self.room_id}.{spec.sensor}", quantity, _quantize(value, spec)))
        return tuple(samples)


class EnergyMeter:
    """Class 1 energy meter of one Actuator (SDD Table 11: +-1 %, 1 Wh)."""

    def __init__(self, gain):
        self.gain = gain
        self.register_wh = 0.0

    def read(self, true_wh):
        """Whole Wh the register advanced during the step."""
        before = int(self.register_wh)
        self.register_wh += true_wh * self.gain
        return int(self.register_wh) - before


class RoomMeters:
    """The energy meters of every Actuator of a Room."""

    def __init__(self, room_id, seed):
        self.meters = {kind: EnergyMeter(1.0 + _rng(seed, "meter", room_id, kind)
                                         .uniform(-0.5, 0.5) * METER_ACCURACY)
                       for kind in ACTUATOR_KINDS}

    def read(self, energy_wh):
        """kind -> whole Wh of the step; None stays None (the Room has no such Actuator)."""
        return {kind: None if value is None else self.meters[kind].read(value)
                for kind, value in energy_wh.items()}
