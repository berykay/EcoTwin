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
| `add_noise.py` | Adds sensor readings to a simulator Evaluation Log, using the simulator's own sensor model |
| `comfort.py` | Comfort score (ASHRAE 55 PMV/PPD × CO₂ × PM2.5), kept for reporting later |
| `tests/` | unittest suite |

## Sensor model

There is one sensor model, in `simulator/generators/sensors.py`; Twin Runs
publish it live and `add_noise.py` applies it offline (e.g. for the ML
training weeks of `ml/make_dataset.sh`). A reading is

```
reading = round(clip(true + offset + e_t))     range and resolution of SDD Table 11
```

- `offset`: the sensor's calibration error, fixed for the run, within ±½ of the
  datasheet accuracy at the true value.
- `e_t`: each Room's own zero-mean Gaussian process over (T, RH, CO₂, PM2.5):

  ```
  z_t = Φ z_(t−1) + √(I − Φ²) ε_t        ε_t ~ N(0, I), z_0 ~ N(0, I)
  e_t = D(s_(t−1)) C z_t
  ```

  At every step the covariance is `D(s) R D(s)`: `s` is the Room's previous
  state, `R = C Cᵀ` its noise correlations (T–RH −0.5, T–CO₂ 0.1) and `D(s)` the
  spreads: 0.15 × the datasheet accuracy at the reading, times a factor for
  each context of the previous step (occupied, window open, AC on, ventilation
  on). Φ = exp(−1 min / τ), τ = 5, 5, 3, 2 min. Given the physics, the noise is
  a Gaussian process with `Cov(e_t, e_u) = D_t C Φ^|t−u| Cᵀ D_u`.

Parameters per Room kind are at the top of `sensors.py` (`OFFICE_NOISE`,
`CLASSROOM_NOISE`); single Rooms can be given their own in `PER_ROOM_NOISE`.
`add_noise.py --seed` with the Scenario's seed gives the readings a Twin Run of
that Scenario would publish.

## Use

From `simulator/`, then from `data/generation/`:

```bash
python -m tools.run_baseline
```

```bash
pip install -r requirements.txt
python add_noise.py ../generated/evaluation-logs/base-w46.csv --seed 4319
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
