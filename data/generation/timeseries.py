"""Time series from the Gaussian mixtures: seasons, regimes and AR(1) steps.

Three levels, slowest first:

1. Season (whole floor). Every 4 weeks the rng picks the season the floor heads
   to next. Neighbouring seasons are likely, a far jump is rare
   (winter <-> summer), like a Levy flight: mostly short steps, sometimes long.
   The "season mix" (share of winter / transition / summer) glides to the new
   season over a few days, so the change looks like weather turning.

2. Regime (per Room). A regime is one Gaussian (Component) of the Room. On
   average every MEAN_REGIME_MINUTES the regime is drawn again, with
   probability = Component weight x share of its season in the current mix.

3. Values (per Room). Each step pulls the values back to the regime's mean and
   adds noise (AR(1)):

       x_t = mean + B (x_prev - mean) + N e_t,      e_t ~ N(0, I)

   with B = L diag(phi) L^-1 and N = L diag(sqrt(1 - phi^2)), where L is the
   Cholesky factor of the regime's covariance and phi = exp(-step / tau) for
   each variable. Two properties follow:
   - staying in one regime long enough, the values have exactly the regime's
     hand-tuned mean and covariance (so the comfort tuning carries over);
   - the noise covariance N N^T is always valid, whatever the time constants.
   When the regime changes the values glide to the new mean; they never jump.
"""

import math

import numpy as np

import gmm
from rooms import VARIABLES

SEASONS = ("winter", "transition", "summer")
SEASON_BLOCK_WEEKS = 4
SEASON_GLIDE_DAYS = 3
# Probability of the next season, given the current one.
SEASON_TRANSITIONS = {
    "winter":     {"winter": 0.60, "transition": 0.35, "summer": 0.05},
    "transition": {"winter": 0.35, "transition": 0.30, "summer": 0.35},
    "summer":     {"winter": 0.05, "transition": 0.35, "summer": 0.60},
}

MEAN_REGIME_MINUTES = 120

# How fast each variable returns to its regime mean (minutes).
TIME_CONSTANT_MINUTES = {
    "outdoor_temperature_c": 180,
    "temperature_c": 30,
    "relative_humidity_pct": 30,
    "co2_ppm": 15,
    "pm25_ugm3": 20,
}


def season_plan(steps, step_minutes, rng):
    """Season the floor heads to, and the gliding season mix, for every step.

    Returns (target season name per step, mix[steps, 3] in SEASONS order).
    """
    steps_per_block = SEASON_BLOCK_WEEKS * 7 * 24 * 60 // step_minutes
    blocks = math.ceil(steps / steps_per_block)

    targets = [str(rng.choice(SEASONS))]
    for _ in range(blocks - 1):
        chances = SEASON_TRANSITIONS[targets[-1]]
        targets.append(str(rng.choice(SEASONS, p=[chances[s] for s in SEASONS])))

    glide = 1 - math.exp(-step_minutes / (SEASON_GLIDE_DAYS * 24 * 60))
    mix = np.empty((steps, len(SEASONS)))
    current = np.eye(len(SEASONS))[SEASONS.index(targets[0])]
    for t in range(steps):
        target = np.eye(len(SEASONS))[SEASONS.index(targets[t // steps_per_block])]
        current = current + glide * (target - current)
        mix[t] = current

    target_per_step = [targets[t // steps_per_block] for t in range(steps)]
    return target_per_step, mix


def ar1_matrices(component, step_minutes):
    """(mean, B, N) of the AR(1) step for one regime (see module docstring)."""
    lower = np.linalg.cholesky(gmm.covariance(component))
    phi = np.array([math.exp(-step_minutes / TIME_CONSTANT_MINUTES[name])
                    for name in VARIABLES])
    pull = lower @ np.diag(phi) @ np.linalg.inv(lower)
    noise = lower @ np.diag(np.sqrt(1 - phi ** 2))
    return gmm.mean_vector(component), pull, noise


def simulate_room(components, mix, step_minutes, rng):
    """Time series of one Room. Returns (regime index per step, readings[steps, 5])."""
    steps = len(mix)
    matrices = [ar1_matrices(c, step_minutes) for c in components]
    weights = np.array([c.weight for c in components], dtype=float)
    season_of = [SEASONS.index(c.season) for c in components]
    redraw_chance = step_minutes / MEAN_REGIME_MINUTES

    def draw_regime(season_mix):
        chances = weights * season_mix[season_of]
        return rng.choice(len(components), p=chances / chances.sum())

    regime = draw_regime(mix[0])
    mean, _, _ = matrices[regime]
    x = rng.multivariate_normal(mean, gmm.covariance(components[regime]))

    regimes = np.empty(steps, dtype=int)
    values = np.empty((steps, len(VARIABLES)))
    for t in range(steps):
        if t > 0:
            if rng.random() < redraw_chance:
                regime = draw_regime(mix[t])
            mean, pull, noise = matrices[regime]
            x = mean + pull @ (x - mean) + noise @ rng.standard_normal(len(VARIABLES))
        regimes[t] = regime
        values[t] = x
    # Clip/round only the output; the internal state stays unclipped.
    return regimes, gmm.as_sensor_readings(values)
