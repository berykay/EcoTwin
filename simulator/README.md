# Simulator

`SIM_MODE` selects what `main.py` runs: `demo` (the default, described below) or
`v1`, the full-floor simulator defined in
[docs/contracts/simulator-v1.md](../docs/contracts/simulator-v1.md). Any other
value exits with code 2.

How the data is made (physics, sensors with noise and faults, Scenarios) is
documented in [docs/simulator/](../docs/simulator/README.md).

## Full-floor simulator (SIM_MODE=v1)

`runner.py` waits for run control on `ecotwin/v1/control` and runs one run at a
time (IF-06):

- **Twin Run** in lockstep with EcoTwin. Each step the physics runs, its true
  values go to the Evaluation Log, and the sensor readings, device reports,
  window and card events and the clock are published. The simulator then waits
  for EcoTwin's acknowledgement and Commands; Commands take effect from the next
  step. Without an acknowledgement EcoTwin counts as disconnected, the devices
  keep their state and the run goes on at its Speed-up. At the start every
  device is in Standby. A Twin Run can be paused between two steps and
  fast-forwarded to a step: the minutes before it are computed at once, with
  the Manual Behaviour Model running the devices and nothing published, so
  EcoTwin does not see them; the Evaluation Log still has every minute.
- **Baseline Run**: the Manual Behaviour Model operates the devices, only the
  run status is published, and the run goes as fast as it can.

Environment: `MQTT_HOST`, `MQTT_PORT`, `SIM_DATA_DIR` (the repository's
`data/`), `SIM_ACK_TIMEOUT_S` (5), `SIM_COMMAND_TIMEOUT_S` (2),
`SIM_CONNECT_TIMEOUT_S` (10). Without a broker it exits with code 1.

Trying it with a broker on localhost, in three terminals from `simulator/`:

```powershell
$env:SIM_MODE = "v1"; python main.py
python -m tools.fake_twin --run-id twin-1      # acknowledges every step
python -m tools.start_run --run-id twin-1      # Twin Run of mock-w46 at 600x
```

| Module | What |
| --- | --- |
| `runner.py` | Run control, Twin Run (lockstep) and Baseline Run |
| `messaging/topics.py` | Topic names of SDD Table 17 |
| `messaging/messages.py` | Builds and checks every message of contract section 5; `build_step` gives all messages of one step, clock last |
| `messaging/run_control.py` | Run start, stop, pause, resume and fast-forward requests and their status (IF-06) |
| `messaging/lockstep.py` | Waits for EcoTwin's acknowledgement and Commands of each step; disconnected state |
| `messaging/bus.py` | MQTT client (QoS 1, no retain) and an in-memory bus for tests |
| `tools/fake_twin.py` | Fake EcoTwin: acknowledges every step, can send Commands |
| `tools/start_run.py` | Starts a run over MQTT and follows its status |

The tests run without a broker. Against a real one:
`$env:MQTT_TEST_HOST = "localhost"` before running them.

## Baseline Run (offline, implemented)

The deterministic floor physics and the Baseline Run of contract section 7 run
without MQTT. From `simulator/`:

```bash
pip install -r requirements.txt
python -m tools.make_mock_scenario     # (re)writes data/fixtures/mock-w46
python -m tools.run_baseline           # writes data/generated/evaluation-logs/base-w46.csv
python -m unittest discover -s tests
```

| Module | What |
| --- | --- |
| `scenarios/defaults.py` | Room and Actuator parameters (SDD Table 12, prototype values) |
| `scenarios/loader.py` | Reads and checks the Scenario files (`file:line: problem` on errors) |
| `models/thermal.py` | Two-node heat balance (room air + walls), exact solution per step |
| `models/air.py` | CO₂, PM2.5 and humidity balances, exact solution per step |
| `models/hvac.py` | Air flows and energy of air conditioner, ventilation unit, purifier |
| `models/baseline.py` | Manual Behaviour Model: weekdays 08:00–18:00 on, AC at 22 °C |
| `models/floor.py` | Room state, occupancy per step, the step loop |
| `generators/evaluation_log.py` | Evaluation Log CSV of contract section 8 |
| `tools/make_mock_scenario.py` | MOCK Scenario `mock-w46` (not real data) |
| `tools/run_baseline.py` | Runs a Baseline Run and writes its Evaluation Log |
| `generators/sensors.py` | Sensors of SDD Table 11 and class 1 energy meters: what EcoTwin receives |

The Evaluation Log holds the true, noise-free room state. Occupancy and window
events inside a step count for the whole step. Not modelled: solar gains,
dehumidification by the air conditioner, faults.

**Sensors.** A reading is `round(clip(true + offset + noise, range), resolution)`.
The offset is the sensor's calibration error: fixed during a run, within half
of the datasheet accuracy at the true value (SHT40 ±0.2 °C and ±1.8 %RH, SCD41
±(50 ppm + 2.5 % or 3 %), SPS30 ±10 µg/m³ or ±10 %). The noise is each Room's
own zero-mean Gaussian process, smooth in time (AR(1), τ = 5, 5, 3, 2 min),
whose covariance `D(s) R D(s)` follows the Room's previous state: spreads of
0.15 × the accuracy at the reading, larger while the Room was occupied, the
window open, the AC or the ventilation on; T–RH correlated −0.5. An energy
meter has a gain error within ±0.5 %, keeps a register and reports the whole
Wh it advanced in a step, so the steps add up to the true energy within 1 %.
All random numbers come from the Scenario seed and the sensor id: the same
Scenario gives the same readings. `data/generation/add_noise.py` applies the
same model to an Evaluation Log offline (without faults).

**Sensor faults** (`models/faults.py`) come from the Scenario's optional
`faults.yaml`: during a `sensor_spike` the sensor reports impossible values
(−40 °C, 0 %RH, 0 ppm, 1000 µg/m³), during a `sensor_dropout` it reports nothing
and its samples are missing from IF-01, and a `stuck_sensor` repeats the readings
of the fault's first step for every quantity it measures. The mock generator
draws them with a Poisson process per sensor and type (exponential gaps): a spike
every 6 h on average lasting 1–3 min, a dropout about once a week lasting
10 min–3 h, a stuck sensor about once in two weeks lasting 45 min–4 h
(`FAULT_TYPES` in `tools/make_mock_scenario.py`). The noise keeps running under
a fault, so faults change no other reading.

The simulator publishes one illustrative room's telemetry over MQTT. It is a
deterministic product demo, not calibrated building physics or a machine-learning
model. Each process starts at 22 °C and 1100 ppm CO₂ with ventilation off.

## Room model

`models/room.py` treats the classroom as one well-mixed air volume (no spatial
gradients) and solves two first-order balances:

```
CO2   V · dC/dt   = Q · (C_out − C) + G · 10⁶
Heat  Cth · dT/dt = H · (T_out − T) + P
```

`Q` is outdoor-air flow (infiltration, plus the fan when on), `G` the CO₂ produced
by the internal demo occupancy, `H` the heat-loss conductance (envelope +
infiltration + fan air after heat recovery) and `P` heating plus occupant heat.
Inputs are constant within a step, so each step uses the exact solution
`x(t+dt) = x_eq + (x(t) − x_eq) · exp(−dt/τ)`. Results therefore do not depend on
how time is split into steps, never overshoot the equilibrium, and are fully
reproducible for the same start state and command sequence (there is no noise).

All parameters live in `scenarios/demo_v1.py` (`RoomParameters`). With the
defaults:

| | Fan off | Fan on |
| --- | --- | --- |
| Total air change | 0.5 /h | 6 /h |
| CO₂ equilibrium / time constant | ≈ 4164 ppm / 120 min | ≈ 732 ppm / 10 min |
| Temperature equilibrium / time constant | ≈ 24.5 °C / 98 min | ≈ 21.0 °C / 70 min |

So switching the fan on visibly lowers CO₂ within a few samples (about −35 ppm
in the first simulated minute from ~1100 ppm), and the room slowly cools.
Switching it off lets CO₂ climb again. The values are plausible for a 10 × 8 × 3 m
classroom but are chosen for explanation, not fitted to a real building.
`demo_occupants` (24) only drives the source terms; it is never published and is
not a real or predicted headcount. `validate_parameters` rejects parameter sets
whose start or equilibrium values would leave the backend's accepted ranges
(CO₂ 350–5000 ppm, temperature −20–60 °C). A command takes effect from the next
step.

## Timing and MQTT

Every `DEMO_INTERVAL_SECONDS` of real time, defaulting to 2 seconds, the simulator
advances one simulated minute (`SIM_STEP_SECONDS = 60`). The value must be between 0.1 and 3600 seconds.
Each process start creates a new UUID `run_id` and resets the room state and
sequence. Telemetry is sent without MQTT retain, at QoS 1, on
`ecotwin/demo/telemetry` with this JSON shape:

```json
{
  "schema_version": 1,
  "scenario_id": "demo-v1",
  "run_id": "<uuid created at process start>",
  "room_id": "demo-room",
  "sequence": 0,
  "simulated_at": "<timezone-aware ISO 8601 timestamp>",
  "temperature_c": 22.03,
  "co2_ppm": 1125.4,
  "ventilation_on": false,
  "last_command_id": null
}
```

The simulator subscribes at QoS 1 to
`ecotwin/demo/commands/demo-room`. Commands should not be retained and use this
shape:

```json
{
  "schema_version": 1,
  "room_id": "demo-room",
  "command_id": "<uuid>",
  "enabled": true
}
```

Valid commands set ventilation on or off and their `command_id` is echoed in
subsequent telemetry. Repeated IDs with the same setting are idempotent; reusing
an ID with a different setting is ignored. Malformed commands are logged and
ignored. The simulator subscribes again after every reconnect and does not keep a
telemetry backlog while disconnected.

## Run

From the repository root, use `docker compose up --build`. For local development,
run from this directory:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:MQTT_HOST = "localhost"
.\.venv\Scripts\python.exe main.py
```

The broker address defaults to `localhost:1883` and can be changed with
`MQTT_HOST` and `MQTT_PORT`. Set `DEMO_INTERVAL_SECONDS` to adjust the real-time
interval. Ctrl+C stops cleanly.

## Tests

Run the standard-library unit tests from this directory:

```powershell
py -3 -m unittest discover -s tests
```
