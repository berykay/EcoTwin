"""Standard Gaussian mixture sampling for one Room.

1. Pick a Component for every sample, with probability = its weight.
2. Draw the sample from that Component's multivariate normal distribution.
3. Make the values look like sensor readings: clip to the sensor range and
   round to the sensor resolution (design document, Table 11).
"""

import numpy as np

from rooms import VARIABLES

# variable: (lowest, highest, decimals). Resolution 0.1 -> 1 decimal, 1 -> 0.
# Outdoor temperature is weather data, not a room sensor, so it has no range.
SENSOR_LIMITS = {
    "outdoor_temperature_c": (-np.inf, np.inf, 1),
    "temperature_c": (-40.0, 125.0, 1),
    "relative_humidity_pct": (0.0, 100.0, 1),
    "co2_ppm": (400.0, 5000.0, 0),
    "pm25_ugm3": (0.0, 1000.0, 1),
}


def mean_vector(component):
    return np.array([component.mean[name] for name in VARIABLES])


def covariance(component):
    """Covariance matrix = std * correlation * std."""
    std = np.array([component.std[name] for name in VARIABLES])
    correlation = np.eye(len(VARIABLES))
    for (first, second), value in component.correlations.items():
        i, j = VARIABLES.index(first), VARIABLES.index(second)
        correlation[i, j] = correlation[j, i] = value
    return correlation * np.outer(std, std)


def as_sensor_readings(values):
    """Clip every column to its sensor range and round it to the sensor resolution."""
    readings = values.copy()
    for column, name in enumerate(VARIABLES):
        lowest, highest, decimals = SENSOR_LIMITS[name]
        readings[:, column] = np.round(np.clip(readings[:, column], lowest, highest), decimals)
    return readings


def sample(components, count, rng):
    """Draw `count` samples. Returns (component index per sample, values[count, 5])."""
    weights = np.array([c.weight for c in components], dtype=float)
    picks = rng.choice(len(components), size=count, p=weights / weights.sum())

    values = np.empty((count, len(VARIABLES)))
    for index, component in enumerate(components):
        chosen = picks == index
        values[chosen] = rng.multivariate_normal(
            mean_vector(component), covariance(component), size=chosen.sum()
        )
    return picks, as_sensor_readings(values)
