# Data generation

The data of EcoTwin now comes from the simulator:

- the physics (true values) and the sensor noise live in `simulator/`
  (see `simulator/README.md`, section "SIM_MODE=v1");
- this folder keeps the comfort score, to report the comfort of twin and
  baseline runs later.

| File | What |
| --- | --- |
| `comfort.py` | Comfort score (ASHRAE 55 PMV/PPD × CO₂ factor × PM2.5 factor) |
| `tests/test_comfort.py` | Its tests |

```bash
pip install -r requirements.txt
python -m unittest discover -s tests
```

## Comfort score

```
comfort_score = 100 × thermal × co2_factor × pm25_factor
```

- `thermal`: PMV/PPD (ISO 7730 algorithm, as used by ASHRAE 55). Assumes
  radiant temperature = air temperature, an air speed of 0.1 m/s and 1.1 met.
  Clothing comes from outdoor temperature (ASHRAE 55 clothing model).
  1 at PPD 5 %, 0 at PPD 50 %.
- `co2_factor`: 1 up to 800 ppm, 0.6 at 1200 ppm (alert limit), 0 at 2000 ppm.
- `pm25_factor`: 1 up to 15 µg/m³, 0.6 at 35 µg/m³ (alert limit), 0 at 75 µg/m³.
