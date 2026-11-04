# Data generation

Turns the true, noise-free room values of the simulator into sensor readings.

```
simulator/tools/run_baseline.py  →  data/generated/evaluation-logs/<run>.csv   (true values, physics)
data/generation/add_noise.py     →  data/generated/measured/<run>.csv          (+ noisy readings)
```

Both output folders are ignored by Git.

## Files

| File | What |
| --- | --- |
| `sensor_noise.py` | Zero-mean, smooth sensor noise whose covariance follows the Room's previous state |
| `add_noise.py` | Adds that noise to a simulator Evaluation Log |
| `comfort.py` | Comfort score (ASHRAE 55 PMV/PPD × CO₂ × PM2.5), kept for reporting later |
| `tests/` | unittest suite |

## Sensor noise

For every Room the noise `e` on (T, RH, CO₂, PM2.5) is

```
z_t = Φ z_(t−1) + √(I − Φ²) ε_t        ε_t ~ N(0, I), z_0 ~ N(0, I)
e_t = D(s_(t−1)) C z_t
reading_t = Q(true_t + e_t)            clip to range + round to resolution (SDD Table 11)
```

- Zero mean. At every step the covariance is `D(s) R D(s)`: `s` is the Room's
  previous state, `R = C Cᵀ` the Room's noise correlation matrix (T–RH −0.5,
  T–CO₂ 0.1) and `D(s)` the spreads.
- Spread = `share_of_accuracy` (0.15) × datasheet accuracy at the reading
  (e.g. CO₂ ±(50 ppm + 2.5 %)), multiplied by a factor for each active
  context: occupied, window open, air conditioner on, ventilation on.
- Φ = exp(−1 min / τ), τ = 5, 5, 3, 2 min: the noise is smooth, not white.
- Given the physics, the noise is a Gaussian process with
  `Cov(e_t, e_u) = L_t Φ^|t−u| L_uᵀ`, `L_t = D(s_(t−1)) C`.

Parameters per Room kind are at the top of `sensor_noise.py`; single Rooms can
be overridden in `PER_ROOM`.

## Use

From `simulator/`, then from `data/generation/`:

```bash
python -m tools.run_baseline
```

```bash
pip install -r requirements.txt
python add_noise.py ../generated/evaluation-logs/base-w46.csv --seed 42
python -m unittest discover -s tests
```

The output has every Evaluation Log column plus `measured_temperature_c`,
`measured_relative_humidity_pct`, `measured_co2_ppm` and `measured_pm25_ugm3`,
and a `# noise_seed:` header line. The same log and seed give the same file.

## Comfort score

Not used by the pipeline yet; kept to report comfort of twin and baseline runs.

```
comfort_score = 100 × thermal × co2_factor × pm25_factor
```

- `thermal`: PMV/PPD (ISO 7730 algorithm, as used by ASHRAE 55). Assumes
  radiant temperature = air temperature, an air speed of 0.1 m/s and 1.1 met.
  Clothing comes from outdoor temperature (ASHRAE 55 clothing model).
  1 at PPD 5 %, 0 at PPD 50 %.
- `co2_factor`: 1 up to 800 ppm, 0.6 at 1200 ppm (alert limit), 0 at 2000 ppm.
- `pm25_factor`: 1 up to 15 µg/m³, 0.6 at 35 µg/m³ (alert limit), 0 at 75 µg/m³.
