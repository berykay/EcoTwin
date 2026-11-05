# Single-room demo simulator

`SIM_MODE` selects what `main.py` runs: `demo` (the default, described below) or
`v1`, the full-floor simulator defined in
[docs/contracts/simulator-v1.md](../docs/contracts/simulator-v1.md). Any other
value exits with code 2.

## SIM_MODE=v1: free run (implemented)

Two layers, as on a real floor:

| Layer | What | Who sees it |
| --- | --- | --- |
| Hidden | Physics (`models/`): the true state of every Room | Only the Evaluation Log (`data/generated/evaluation-logs/<run_id>.csv`) |
| Exposed | Sensors (`generators/sensors.py`): true value + the Room's noise process, clipped and rounded (SDD Table 11) | Everyone, over MQTT |

Every step it publishes, on the contract's topics: 12 window messages per Room
(IF-03), the readings (IF-01) and device states with energy (IF-02) of every
Room, then the clock (IF-04); status `running` / `finished` (IF-06) at start and
end. "Free" means it does not wait for EcoTwin yet (no lockstep, no Commands):
the devices follow the Manual Behaviour Model and a step takes `60 / SIM_SPEED_UP`
seconds. The Evaluation Log header says `run_type: free`.

Settings (environment): `SIM_SCENARIO` (mock-w46), `SIM_RUN_ID` (free-<scenario>),
`SIM_SPEED_UP` (60, from 1 to 600), `SIM_NOISE_SEED` (42), `SIM_DATA_DIR`,
`SIM_START_AT` (00:00: steps of the first day before this time run without
publishing or waiting), `SIM_CONNECT_TIMEOUT` (10 s), `MQTT_HOST`, `MQTT_PORT`.
In Docker Compose it is the `simulator-v1` service (defaults there: speed-up 120,
start at 07:30, so devices switch on after 15 s and the first class starts after
about a minute); its true values stay in the `simulator_truth` volume. The demo
simulator is no longer started by Compose.

Sensor noise (`generators/sensors.py`), per Room:

```
z_t = Φ z_(t−1) + √(I − Φ²) ε_t        ε_t ~ N(0, I)
e_t = D(s_(t−1)) C z_t                 zero mean, covariance D(s) R D(s)
reading_t = Q(true_t + e_t)
```

`D(s)`: spreads from the datasheet accuracy at the reading, times factors for
occupied, window open, AC on, ventilation on in the previous step; `R = C Cᵀ`
the Room's noise correlations; Φ = exp(−1 min / τ), τ = 5, 5, 3, 2 min.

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
| `generators/sensors.py` | Sensor noise and readings (used by the free run) |
| `messaging/messages.py` | JSON bodies of IF-01 to IF-06 |
| `free_run.py` | The v1 free run: physics → private log, sensors → MQTT |
| `tools/make_mock_scenario.py` | MOCK Scenario `mock-w46` (not real data) |
| `tools/run_baseline.py` | Runs a Baseline Run and writes its Evaluation Log |

The Evaluation Log holds the true, noise-free room state. Occupancy and window
events inside a step count for the whole step. Not modelled yet: sensor offsets,
solar gains, dehumidification by the air conditioner, faults, and the lockstep
and Commands of a Twin Run.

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
