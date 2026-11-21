"""Simulated sensors of SDD Table 11 and the energy meters (UR-SM-14 to UR-SM-17, UR-SM-19).

Only these readings leave the simulator (IF-01, IF-02); the true values of the
physics go to the Evaluation Log alone. A sensor reading is

    reading = round(clip(true + offset + noise, range), resolution)

- offset: the calibration error of that sensor. It stays fixed during a run and
  lies within half of the datasheet accuracy at the true value (the accuracy of
  the CO2 and PM2.5 sensors grows with the reading).
- noise: each Room's own zero-mean Gaussian process over (T, RH, CO2, PM2.5):

      z_t = Phi z_(t-1) + sqrt(I - Phi^2) eps_t,    eps_t ~ N(0, I),  z_0 ~ N(0, I)
      e_t = D(s_(t-1)) C z_t

  z is a smooth latent noise with unit variance (AR(1), Phi = exp(-1 min / tau)).
  s_(t-1) is the Room's previous state: its true values and its context
  (occupied, window open, air conditioner on, ventilation on). D(s) holds the
  spreads in that state and C is the Cholesky factor of the Room's noise
  correlations R. So every step e_t ~ N(0, D(s) R D(s)): zero mean, a covariance
  that follows the previous state, and smooth in time. Given the physics, the
  noise is a Gaussian process with Cov(e_t, e_u) = D_t C Phi^|t-u| C^T D_u.

A sensor can malfunction (models/faults.py, from the Scenario's faults.yaml):
during a spike it reports impossible values, during a dropout it reports
nothing, so its samples are missing from the step, and a stuck sensor repeats
the readings of the fault's first step.

An energy meter (class 1) has a fixed gain error within half of its 1 %
accuracy. It adds the energy of every step to a register and reports how many
whole Wh the register advanced, so the reported steps add up to the register
although a single step may use less than 1 Wh.

The window contact reports the Window State without error (SDD Table 11). All
random numbers derive from the Scenario seed and the sensor id, so the same
Scenario gives the same readings in every run (UR-SM-09), whatever the order of
the Rooms.
"""

import math
import random
from dataclasses import dataclass, field

from models.faults import SENSOR_DROPOUT, SENSOR_SPIKE, SPIKE_VALUES, STUCK_SENSOR, active_faults

QUANTITIES = ("temperature_c", "relative_humidity_pct", "co2_ppm", "pm25_ugm3")
CONTEXTS = ("occupied", "window_open", "ac_on", "ventilation_on")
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


SPECS = {
    "temperature_c": SensorSpec("th", -40.0, 125.0, 1, lambda v: 0.2),
    "relative_humidity_pct": SensorSpec("th", 0.0, 100.0, 1, lambda v: 1.8),
    "co2_ppm": SensorSpec("aq", 400.0, 5000.0, 0, _co2_accuracy),
    "pm25_ugm3": SensorSpec("aq", 0.0, 1000.0, 1, _pm25_accuracy),
}

METER_ACCURACY = 0.01      # class 1


# ---------------------------------------------------------------- noise process

@dataclass(frozen=True)
class NoiseParameters:
    """The noise process of one Room. Tuples follow the order of QUANTITIES."""

    # Spread of the noise as a share of the datasheet accuracy at the reading.
    share_of_accuracy: float = 0.15
    # How long a noise value persists (minutes).
    time_constant_min: tuple = (5.0, 5.0, 3.0, 2.0)
    # Correlations between the noise of two quantities; pairs not listed are 0.
    # T and RH come from one chip (SHT40): a temperature error gives an opposite RH error.
    correlations: dict = field(default_factory=lambda: {
        ("temperature_c", "relative_humidity_pct"): -0.5,
        ("temperature_c", "co2_ppm"): 0.1,
    })
    # Spread multipliers while a context was active in the previous step (they multiply together).
    context_factors: dict = field(default_factory=lambda: {
        "occupied":       (1.5, 1.2, 1.5, 1.3),   # people moving and breathing near the sensor
        "window_open":    (2.0, 1.5, 1.2, 2.0),   # draft and outdoor air at the sensor
        "ac_on":          (1.3, 1.1, 1.0, 1.0),   # air conditioner blowing
        "ventilation_on": (1.2, 1.2, 1.2, 1.2),   # supply air
    })


OFFICE_NOISE = NoiseParameters()
CLASSROOM_NOISE = NoiseParameters(context_factors={
    "occupied":       (1.8, 1.4, 1.8, 1.6),       # many people
    "window_open":    (2.0, 1.5, 1.2, 2.0),
    "ac_on":          (1.3, 1.1, 1.0, 1.0),
    "ventilation_on": (1.2, 1.2, 1.2, 1.2),
})
# Parameters of single Rooms that differ from their kind, e.g.
# "office-3": replace(OFFICE_NOISE, share_of_accuracy=0.25)
PER_ROOM_NOISE = {}

QUIET = dict.fromkeys(CONTEXTS, False)


def noise_parameters(room_id):
    if room_id in PER_ROOM_NOISE:
        return PER_ROOM_NOISE[room_id]
    return CLASSROOM_NOISE if room_id.startswith("classroom-") else OFFICE_NOISE


def noise_spreads(params, true_values, context):
    """Standard deviations D(s) of the noise in state s = (true values, context)."""
    spreads = [params.share_of_accuracy * SPECS[q].accuracy(true_values[q]) for q in QUANTITIES]
    for name, factors in params.context_factors.items():
        if context[name]:
            spreads = [s * f for s, f in zip(spreads, factors)]
    return spreads


def correlation_matrix(params):
    n = len(QUANTITIES)
    matrix = [[1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]
    for (first, second), value in params.correlations.items():
        i, j = QUANTITIES.index(first), QUANTITIES.index(second)
        matrix[i][j] = matrix[j][i] = value
    return matrix


def cholesky(matrix):
    """Lower-triangular C with C C^T = matrix (matrix symmetric positive definite)."""
    n = len(matrix)
    lower = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1):
            rest = matrix[i][j] - sum(lower[i][k] * lower[j][k] for k in range(j))
            if i == j:
                if rest <= 0:
                    raise ValueError("correlation matrix is not positive definite")
                lower[i][i] = math.sqrt(rest)
            else:
                lower[i][j] = rest / lower[j][j]
    return lower


class RoomNoise:
    """The noise process of one Room; call `next` once per step, in step order."""

    def __init__(self, params, rng, step_minutes=1.0):
        self.params = params
        self.rng = rng
        self.phi = [math.exp(-step_minutes / tau) for tau in params.time_constant_min]
        self.cholesky = cholesky(correlation_matrix(params))
        self.z = [rng.gauss(0.0, 1.0) for _ in QUANTITIES]
        self.previous = None

    def next(self, true_values, context):
        """Noise (one value per quantity) for the step whose state is (true_values, context)."""
        if self.previous is None:
            self.previous = (true_values, context)        # first step: no earlier state
        else:
            self.z = [p * z + math.sqrt(1 - p * p) * self.rng.gauss(0.0, 1.0)
                      for p, z in zip(self.phi, self.z)]
        spreads = noise_spreads(self.params, *self.previous)
        mixed = [sum(c * z for c, z in zip(row, self.z)) for row in self.cholesky]     # C z
        self.previous = (true_values, context)
        return [s * m for s, m in zip(spreads, mixed)]


# ---------------------------------------------------------------- sensors

def _rng(seed, *parts):
    # Seeding with a text is stable across processes and Python versions 3.2+.
    return random.Random(":".join(str(p) for p in (seed,) + parts))


def _quantize(value, spec):
    value = min(spec.high, max(spec.low, value))
    return int(round(value)) if spec.decimals == 0 else round(value, spec.decimals)


class RoomSensors:
    """The temperature/humidity sensor (<room>.th) and the air-quality sensor (<room>.aq) of a Room."""

    def __init__(self, room_id, seed, noise_scale=1.0, faults=()):
        self.room_id = room_id
        self._noise_scale = noise_scale
        self.faults = list(faults)          # models.faults.Fault of this Room's sensors
        # Offset of each quantity as a share of its accuracy, within -0.5 .. 0.5.
        self.offset_share = {q: _rng(seed, "offset", room_id, q).uniform(-0.5, 0.5)
                             for q in QUANTITIES}
        self.noise = RoomNoise(noise_parameters(room_id), _rng(seed, "noise", room_id))
        self._frozen = {}                   # (sensor_id, quantity) -> reading of a stuck sensor

    def read(self, true_values, context=None, at=None):
        """Readings for one step as (sensor_id, quantity, value), in the order of QUANTITIES.

        true_values: quantity -> true value at the end of the step.
        context: occupied, window_open, ac_on, ventilation_on of the step (default: all False).
        at: simulated time of the reading, to apply faults (None: no faults).
        A sensor in dropout gives no samples; a stuck sensor repeats the readings of
        the first step of its fault (also when a dropout hid that step); a spiking
        sensor gives SPIKE_VALUES.
        """
        # The noise advances every step, faulty or not, so a fault never shifts later readings.
        noise = self.noise.next(true_values, context or QUIET)
        samples = []
        for quantity, error in zip(QUANTITIES, noise):
            spec = SPECS[quantity]
            sensor_id = f"{self.room_id}.{spec.sensor}"
            faults = active_faults(self.faults, sensor_id, at) if at is not None else set()
            true = true_values[quantity]
            value = _quantize(true + self.offset_share[quantity] * spec.accuracy(true)
                              + error * self._noise_scale, spec)
            if STUCK_SENSOR in faults:
                value = self._frozen.setdefault((sensor_id, quantity), value)
            else:
                self._frozen.pop((sensor_id, quantity), None)
            if SENSOR_DROPOUT in faults:
                continue
            if SENSOR_SPIKE in faults and STUCK_SENSOR not in faults:
                value = SPIKE_VALUES[quantity]
            samples.append((sensor_id, quantity, value))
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
