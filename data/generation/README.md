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
| `generate.py` | Writes `data/generated/<room_id>.csv` (ignored by Git) |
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

## Use

```bash
pip install -r requirements.txt
python generate.py --summary                  # score at each Gaussian's mean
python generate.py --samples 5000 --seed 42   # writes the CSVs
python -m unittest discover -s tests
```

Run these commands from `data/generation`.

CSV columns: `room_id, component, season, outdoor_temperature_c, temperature_c,
relative_humidity_pct, co2_ppm, pm25_ugm3, comfort_score`.

## Tuning by hand

Each Component in `rooms.py` has a `comfortable` flag that says what we intend.
A test checks that the comfort score at the mean is at least 70 for comfortable
Components and at most 50 for the others. After you change a mean, run
`--summary` to see the new scores.
