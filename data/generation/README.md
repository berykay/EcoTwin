# Data generation

Synthetic sensor data for every Room, drawn from a hand-made Gaussian mixture
model (GMM) per Room. Every sample gets a comfort score (0–100) inspired by
ASHRAE Standard 55.

## Variables

| Column | Source (design document) | Range / resolution |
| --- | --- | --- |
| `outdoor_temperature_c` | Weather data (IF-07) | – / 0.1 °C |
| `temperature_c` | SHT40 (Table 11) | −40…125 °C / 0.1 |
| `relative_humidity_pct` | SHT40 (Table 11) | 0…100 %RH / 0.1 |
| `co2_ppm` | SCD41 (Table 11) | 400…5000 ppm / 1 |
| `pm25_ugm3` | SPS30 (Table 11) | 0…1000 µg/m³ / 0.1 |

Window state and energy are not generated.

## Files

| File | What |
| --- | --- |
| `rooms.py` | The Gaussians of every Room. **This is the file to tune by hand.** |
| `comfort.py` | Comfort score: ASHRAE 55 PMV/PPD × CO₂ factor × PM2.5 factor |
| `gmm.py` | Standard GMM sampling, then clip/round to the sensor specs |
| `timeseries.py` | Time series: season roll every 4 weeks, regime switching, AR(1) |
| `generate.py` | Writes `data/generated/<room_id>.csv` (ignored by Git) |
| `sensor_noise.py` | Zero-mean, smooth sensor noise whose covariance follows the Room's previous state |
| `add_noise.py` | Adds that noise to a simulator Evaluation Log → `data/generated/measured/` |
| `tests/` | unittest suite |

## Comfort score

```
comfort_score = 100 × thermal × co2_factor × pm25_factor
```

- `thermal`: PMV/PPD (ISO 7730 algorithm, as used by ASHRAE 55). The score
  assumes radiant temperature = air temperature, an air speed of 0.1 m/s and
  1.1 met. Clothing comes from outdoor temperature (ASHRAE 55 clothing model).
  It is 1 at PPD 5 % and 0 at PPD 50 %.
- `co2_factor`: 1 up to 800 ppm, 0.6 at 1200 ppm (alert limit), 0 at 2000 ppm.
- `pm25_factor`: 1 up to 15 µg/m³, 0.6 at 35 µg/m³ (alert limit), 0 at 75 µg/m³.

## Time series

The default output is a time series (1 min steps, 12 weeks). It has three
levels, slowest first:

1. **Season (whole floor).** Every 4 weeks the rng picks the season the floor
   heads to. Neighbouring seasons are likely and a winter ↔ summer jump is
   rare (5 %), like a Lévy flight: mostly short steps, sometimes a long one.
   The share of each season glides to the new season over about 3 days.
2. **Regime (per Room).** A regime is one Gaussian of the Room. About every
   2 hours the regime is drawn again, with probability = weight × share of its
   season.
3. **Values (per Room).** AR(1): every step pulls the values back towards the
   regime mean and adds noise. Time constants: outdoor 3 h, temperature and
   humidity 30 min, CO₂ 15 min, PM2.5 20 min. If the room stays in one regime,
   the values have exactly that Gaussian's mean and covariance. When the regime
   changes, the values glide; they never jump.

All the numbers above are constants at the top of `timeseries.py`.

## Use

```bash
pip install -r requirements.txt
python generate.py --summary                       # score at each Gaussian's mean
python generate.py --weeks 12 --seed 42            # time series CSVs
python generate.py --independent --samples 5000    # independent samples instead
python -m unittest discover -s tests
```

Run these commands from `data/generation`.

Time-series columns: `step, simulated_at, room_id, season, regime,
outdoor_temperature_c, temperature_c, relative_humidity_pct, co2_ppm,
pm25_ugm3, comfort_score`. `season` is the season the floor is heading to in
that 4-week block. `simulated_at` starts on Monday 2026-01-05 (Ankara time);
the date is only a clock, and the seasons do not follow it.

Independent-sample columns: `room_id, component, season, outdoor_temperature_c,
temperature_c, relative_humidity_pct, co2_ppm, pm25_ugm3, comfort_score`.

## Sensor noise on the physics (Evaluation Log)

The simulator's Baseline Run (`simulator/tools/run_baseline.py`) writes the true,
noise-free room values. `add_noise.py` turns them into sensor readings:

```
z_t = Φ z_(t−1) + √(I − Φ²) ε_t        ε_t ~ N(0, I), z_0 ~ N(0, I)
e_t = D(s_(t−1)) C z_t                 noise of T, RH, CO₂, PM2.5
reading_t = Q(true_t + e_t)            clip + round (SDD Table 11)
```

- Zero mean. At every step the covariance is `D(s) R D(s)`, where `s` is the
  Room's previous state, `R = C Cᵀ` the Room's noise correlation matrix and
  `D(s)` the spreads.
- Spread = `share_of_accuracy` × datasheet accuracy at the reading (e.g. CO₂
  ±(50 ppm + 2.5 %)), multiplied by a factor for each active context: occupied,
  window open, air conditioner on, ventilation on.
- Φ = exp(−1 min / τ), τ = 5, 5, 3, 2 min: the noise is smooth, not white.
- Given the physics, the noise is a Gaussian process with
  `Cov(e_t, e_u) = L_t Φ^|t−u| L_uᵀ`, `L_t = D(s_(t−1)) C`.

Parameters per Room kind are at the top of `sensor_noise.py`; single Rooms can
be overridden in `PER_ROOM`.

```bash
python add_noise.py ../generated/evaluation-logs/base-w46.csv --seed 42
```

The output has every Evaluation Log column plus `measured_temperature_c`,
`measured_relative_humidity_pct`, `measured_co2_ppm` and `measured_pm25_ugm3`.

## Tuning by hand

Each Component in `rooms.py` has a `comfortable` flag that says what we intend.
A test checks that the comfort score at the mean is at least 70 for comfortable
Components and at most 50 for the others. After you change a mean, run
`--summary` to see the new scores.
