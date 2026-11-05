"""Simulated sensors of SDD Table 11 (UR-SM-14 to UR-SM-17): the layer between the
true room state of the physics and the readings everybody else sees.

The physics state stays inside the simulator (and in the private Evaluation
Log); only the readings of this module are published (IF-01).

For every Room the noise e_t = (e_T, e_RH, e_CO2, e_PM2.5) of step t is

    z_t = Phi z_(t-1) + sqrt(I - Phi^2) eps_t,     eps_t ~ N(0, I),  z_0 ~ N(0, I)
    e_t = L(s_(t-1)) z_t,                           L(s) = D(s) C

- z is a smooth latent noise with unit variance; Phi = diag(exp(-1 min / tau_i)).
- s_(t-1) is the Room's previous true state: its four values and its context
  (occupied, window open, air conditioner on, ventilation on).
- D(s) = diag of the noise spreads in state s (see `noise_spreads`).
- C is the Cholesky factor of the Room's noise correlation matrix R.

At every step e_t ~ N(0, Sigma(s_(t-1))) with Sigma(s) = D(s) R D(s): zero mean,
a covariance that changes with the previous state, and AR(1) smoothness. Given
the physics path, e is a zero-mean Gaussian process with
Cov(e_t, e_u) = L_t Phi^|t-u| L_u^T.

The reading is y_t = Q(x_t + e_t): x_t the true value, Q clips to the sensor range
and rounds to its resolution (SDD Table 11).
"""

from dataclasses import dataclass, field

import numpy as np

QUANTITIES = ("temperature_c", "relative_humidity_pct", "co2_ppm", "pm25_ugm3")
CONTEXTS = ("occupied", "window_open", "ac_on", "ventilation_on")

# Sensor range and resolution (SDD Table 11): (lowest, highest, decimals).
SENSOR_LIMITS = {
    "temperature_c": (-40.0, 125.0, 1),
    "relative_humidity_pct": (0.0, 100.0, 1),
    "co2_ppm": (400.0, 5000.0, 0),
    "pm25_ugm3": (0.0, 1000.0, 1),
}


@dataclass(frozen=True)
class NoiseParameters:
    """Noise of one Room. Tuples follow the order of QUANTITIES."""

    # Noise spread as a share of the datasheet accuracy (accuracy includes
    # offsets; the short-term noise of a sensor is a fraction of it).
    share_of_accuracy: float = 0.15
    # How long a noise value persists (minutes).
    time_constant_min: tuple = (5.0, 5.0, 3.0, 2.0)
    # Correlations between the noise of two quantities; pairs not listed are 0.
    # T and RH come from one chip (SHT40): a temperature error gives an opposite
    # RH error.
    correlations: dict = field(default_factory=lambda: {
        ("temperature_c", "relative_humidity_pct"): -0.5,
        ("temperature_c", "co2_ppm"): 0.1,
    })
    # Spread multipliers while a context is active (they multiply together).
    context_factors: dict = field(default_factory=lambda: {
        "occupied":       (1.5, 1.2, 1.5, 1.3),   # people moving and breathing near the sensor
        "window_open":    (2.0, 1.5, 1.2, 2.0),   # draft and outdoor air at the sensor
        "ac_on":          (1.3, 1.1, 1.0, 1.0),   # air conditioner blowing
        "ventilation_on": (1.2, 1.2, 1.2, 1.2),   # supply air
    })


OFFICE = NoiseParameters()
CLASSROOM = NoiseParameters(context_factors={
    "occupied":       (1.8, 1.4, 1.8, 1.6),       # many people
    "window_open":    (2.0, 1.5, 1.2, 2.0),
    "ac_on":          (1.3, 1.1, 1.0, 1.0),
    "ventilation_on": (1.2, 1.2, 1.2, 1.2),
})
# Parameters of single Rooms that differ from their kind, e.g.
# "office-3": replace(OFFICE, share_of_accuracy=0.25)
PER_ROOM = {}


def noise_parameters(room_id):
    if room_id in PER_ROOM:
        return PER_ROOM[room_id]
    return CLASSROOM if room_id.startswith("classroom-") else OFFICE


def datasheet_accuracy(quantity, value):
    """Accuracy of the sensors of SDD Table 11 at a reading."""
    if quantity == "temperature_c":
        return 0.2                                          # SHT40
    if quantity == "relative_humidity_pct":
        return 1.8                                          # SHT40
    if quantity == "co2_ppm":
        return 50 + (0.025 if value <= 1000 else 0.03) * value   # SCD41
    if quantity == "pm25_ugm3":
        return 10.0 if value <= 100 else 0.1 * value             # SPS30
    raise ValueError(quantity)


def noise_spreads(params, state):
    """Standard deviations D(s) of the noise in `state` (dict of values and contexts)."""
    spreads = np.array([params.share_of_accuracy * datasheet_accuracy(q, state[q])
                        for q in QUANTITIES])
    for context, factors in params.context_factors.items():
        if state[context]:
            spreads = spreads * np.array(factors)
    return spreads


def correlation_matrix(params):
    matrix = np.eye(len(QUANTITIES))
    for (first, second), value in params.correlations.items():
        i, j = QUANTITIES.index(first), QUANTITIES.index(second)
        matrix[i, j] = matrix[j, i] = value
    return matrix


class RoomNoise:
    """The noise process of one Room; call `next` once per step, in step order."""

    def __init__(self, params, rng, step_minutes=1.0):
        self.params = params
        self.rng = rng
        self.phi = np.exp(-step_minutes / np.array(params.time_constant_min))
        self.cholesky = np.linalg.cholesky(correlation_matrix(params))
        self.z = rng.standard_normal(len(QUANTITIES))
        self.previous = None

    def next(self, state):
        """Noise for the step whose true state is `state`."""
        if self.previous is None:
            self.previous = state               # first step: no earlier state
        else:
            innovation = self.rng.standard_normal(len(QUANTITIES))
            self.z = self.phi * self.z + np.sqrt(1 - self.phi ** 2) * innovation
        noise = noise_spreads(self.params, self.previous) * (self.cholesky @ self.z)
        self.previous = state
        return noise


def reading(quantity, value):
    """Clip to the sensor range and round to its resolution (SDD Table 11)."""
    lowest, highest, decimals = SENSOR_LIMITS[quantity]
    rounded = round(min(max(value, lowest), highest), decimals)
    return int(rounded) if decimals == 0 else rounded


class RoomSensors:
    """The sensors of one Room: true StepResult in, readings out."""

    def __init__(self, room_id, rng):
        self.noise = RoomNoise(noise_parameters(room_id), rng)

    def read(self, result):
        """Readings {quantity: value} for one floor.StepResult."""
        state = {
            "temperature_c": result.state.air_c,
            "relative_humidity_pct": result.state.relative_humidity_pct(),
            "co2_ppm": result.state.co2_ppm,
            "pm25_ugm3": result.state.pm25_ugm3,
            "occupied": result.headcount > 0,
            "window_open": result.window_open,
            "ac_on": result.devices.ac_on,
            "ventilation_on": result.devices.vent_on and result.energy_wh["vent"] is not None,
        }
        errors = self.noise.next(state)
        return {q: reading(q, state[q] + float(e)) for q, e in zip(QUANTITIES, errors)}
