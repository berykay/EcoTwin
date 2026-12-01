# EcoTwin Backend

EcoTwin itself: a FastAPI service that follows the Simulator's twin runs over
MQTT (simulator-v1), stores the floor data in PostgreSQL, estimates occupancy,
runs the ControlManager, raises Alerts, compares twin and baseline runs and
serves the dashboard API (`docs/contracts/dashboard-api.md`). The older
single-room demo (`/api/demo/*`, demo-v1) is still served for
`scripts/verify_demo.py`.

## Run locally on Windows

From the repository root (the backend imports `ml/` from there):

```powershell
cd backend
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt -r ..\ml\requirements.txt -r requirements-test.txt
alembic upgrade head
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Tests: `python -m pytest -q`; the database tests use the compose PostgreSQL on
`localhost:5433` and are skipped when it is not running.

Configure `DATABASE_URL`, `MQTT_HOST`, and `MQTT_PORT`. Optional bounded
timeouts are `DB_CONNECT_TIMEOUT` (seconds), `DB_STATEMENT_TIMEOUT_MS`,
`HEALTHCHECK_TIMEOUT` (seconds), and `MQTT_OPERATION_TIMEOUT` (seconds).
Defaults target the local development stack. Startup stays available when the
broker or database is down. PostgreSQL initialization runs on the first read or
telemetry write and retries after failures; Paho reconnects to MQTT in the
background.

## API

- `GET /api/health` is dependency-independent liveness.
- `GET /api/health/ready` checks PostgreSQL and MQTT connectivity.
- `GET /api/demo/room` returns `{room_id, name, demo, latest, history, stale}`.
  History contains up to 60 rows from the most recently inserted run, ordered
  oldest to newest. `stale` is true when no row exists or the latest database
  receive time is more than 10 seconds old.
- `POST /api/demo/ventilation` needs an Operator session (`POST /api/session`),
  accepts `{"enabled": true|false}` and returns HTTP 202 after the broker acknowledges a non-retained QoS 1 publish. It does
  not report hardware application; that is acknowledged when a later telemetry
  message includes the returned `command_id` as `last_command_id`.

Telemetry must match the `demo-v1` contract: schema version 1, scenario
`demo-v1`, room `demo-room`, timezone-aware `simulated_at`, and bounded finite
temperature and CO2 readings. Duplicate `(run_id, sequence)` pairs are ignored.
The server records `received_at` using PostgreSQL's clock.

## Database schema and migrations

Tables are defined as SQLAlchemy models in `app/models/` and created by Alembic
revisions in `alembic/versions/`. Run `alembic upgrade head` before starting
uvicorn locally; the Docker image does it automatically before serving. The
single-room demo still writes to `demo_telemetry` through raw psycopg in
`app/db.py`; new code should use `app.db.get_session` and the models. See
[migrations/README.md](migrations/README.md) for the workflow.

## Twin runs (simulator-v1)

`app/twin/` is EcoTwin's side of [docs/contracts/simulator-v1.md](../docs/contracts/simulator-v1.md)
(SDD 3.4, 5.3). Compose starts the simulator with `SIM_MODE=v1`; it waits for a run.

```bash
TOKEN=$(curl -s -X POST localhost:8000/api/session -H "content-type: application/json" \
     -d '{"username": "operator", "password": "123"}' | python -c "import sys, json; print(json.load(sys.stdin)['token'])")
curl -X POST localhost:8000/api/runs -H "authorization: Bearer $TOKEN" -H "content-type: application/json" \
     -d '{"scenario_id": "mock-w46", "run_type": "twin", "speed_up": 600}'
curl localhost:8000/api/twin/status          # active run, last step, Degraded, step timing
curl -X POST localhost:8000/api/runs/<run_id>/stop -H "authorization: Bearer $TOKEN"
curl localhost:8000/api/runs
```

- **Run control (IF-06):** `POST /api/runs` loads the scenario's IF-07 files
  (`config.yaml`, `timetable.csv`, `weather.csv`; never `occupancy.csv` or
  `faults.yaml`) and its Rooms into the tables, records the run, then publishes
  the start. 404 for an unknown scenario, 409 while a Twin Run is active. Status
  messages update `runs` and `run_requests`. The Evaluation Log is written by the
  simulator to `data/generated/evaluation-logs/`. `POST /api/runs/{id}/pause`,
  `/resume` and `/fast-forward` hold the twin run between two steps or skip some
  simulated minutes at once (the simulator's schedule runs the devices meanwhile
  and the comparison leaves them out); a paused run is not Degraded. Run control needs an Operator session (`POST /api/session`).
- **DataAcquisition + StepSynchronizer:** MQTT handlers only queue messages; one
  worker validates them, drops repeats and unknown ids, flags samples outside the
  Plausible Range with `valid = false`, and buffers the rows of a step. When the
  clock and its `data_messages` distinct messages are in, the step is written in
  one transaction, then the acknowledgement is sent. Window States are stored
  on change only (the 5 s repeats keep their Data Age in memory).
- **Degraded:** data incomplete 1 s after the clock (`TWIN_DATA_TIMEOUT_S`) or no
  clock within the step time + 3 s (`TWIN_CLOCK_MARGIN_S`): EcoTwin writes what it
  has, sends no Commands and acknowledges with 0 until a step is complete again.
- **Occupancy:** every committed step is handed to the OccupancyEstimator, which
  runs in its own process (`OCCUPANCY_THREADS`, default 2) so it does not slow the
  lockstep; control uses the newest finished estimate (up to about 11 steps old at
  Speed-up 600, as one estimate takes about 7 steps; steps that arrive while one runs
  are skipped). An estimate more than 30 steps old is not used.
- **ControlManager** (`app/twin/control.py`): every complete step it forms the
  wanted state of each Actuator from the control mode and the URD rules (AC on
  at the middle of the Comfort Band, 22 C as in the Manual baseline, while
  Occupied or 30 min before a class,
  Standby when Unoccupied; window open 5 min with the AC on -> Standby, back On
  when it closes; ventilation 900/700 ppm; purifier 15/10 ug/m3), then applies
  the checks in SDD 2.4 order: override, Setpoint Range 18-26 C, 10 min between
  AC Operating State changes. Manual baseline: weekdays 08-18 everything On, AC 22 C.
  Before the first occupancy estimate (or when the newest one is more than 30
  steps old) a Classroom counts as Occupied during a class, any other Room while
  its CO2 is above 700 ppm; while that CO2 Sensor is silent the Room keeps its last
  state for up to 2 h. Readings older than 180 s (a silent Sensor) drive no rule or
  Alert, and a Sensor that reports one implausible value is not trusted for its
  other quantities in that step. The 10 min rule counts from the reported change; after a restart
  the last changes and the open Alerts are read back from the tables.
  Predictive control (`app/twin/predictive.py`) adds acting in advance: the AC
  starts at the latest suitable time before a class, from the warm-up time it
  learned in the run (a fixed 30 min until the first warm-up), so that the air is at
  the Setpoint 10 min before the class, when the students come in; a Faculty Office is
  pre-conditioned before its professor's usual arrival and from the professor's
  Card Read Event; ventilation starts when the CO2 trend reaches 900 ppm within
  10 min; the purifier starts already above 10 ug/m3. Rule-based control keeps to
  the URD thresholds. In Rule-based control UR-CT-03 is read as "switch the AC On
  with a Comfort Band Setpoint", so it wins over UR-CT-02 for a Classroom whose
  class starts within 30 min.
  Every such interpretation of the URD is listed with its reason in
  [docs/contracts/control-interpretations.md](../docs/contracts/control-interpretations.md).
- **CommandDispatcher:** stores each Command with its Recommendation (text and
  `reason_code`) in `commands`, sends it with the step's acknowledgement count,
  marks it `confirmed_at` when IF-02 echoes its id, and sends it again (same
  `command_id`) until then.
- **AlertManager** (`app/twin/alerts.py`): comfort, CO2, PM2.5, window, silent
  Sensor and connection Alerts, the stuck-Sensor Alert (all readings of a Sensor
  unchanged for 30 min in an Occupied Room, UR-PM-08) and the anomaly Alert (an Actuator
  On for 20 min in an Unoccupied Room that EcoTwin itself does not keep On,
  UR-PM-07) into `alerts`, cleared after 5 min without their condition;
  `GET /api/alerts` (its `code` tells a silent from a stuck Sensor).
- Measured with Docker Desktop on the development laptop: about 9 steps per
  second at Speed-up 600 with the occupancy model (one Simulated Week in about
  19 min; UR-PF-05 allows 20), 20-40 ms per step in the backend.
- `TWIN_ENABLED=0` starts the API without following runs; `SCENARIO_DATA_DIR`
  points at the folder with `scenarios/` and `fixtures/` (`/data` in Docker).

## Occupancy estimates (OccupancyEstimator)

`app/services/occupancy.py` is the SDD's OccupancyEstimator (Table 6, Table 8,
Figure 18) with the database standing in for the TwinStateManager. During a
twin run the TwinService calls it on every committed step (see above): it reads
the last 45 simulated minutes of `telemetry` (+ `sensors`), `actuator_states`
(+ `actuators`), `window_states`, the run's `card_read_events`, the scenario's
`timetable` and `scenarios.config["office_assignment"]`, calls
`ml.predictor.OccupancyPredictor` and writes one `occupancy_estimates` row per
Room (Headcount, Occupancy State, 60 min forecast). The ControlManager gets the
newest finished estimate in process; the API reads the table. The older
background thread (`OCCUPANCY_LOOP=1`, off by default) does the same for every
run in state `running`, without a twin run (for example with
`scripts/seed_occupancy_fixture.py`).

- `GET /api/occupancy?run_id=` returns the newest estimate of every Room of a
  run (`run_id` defaults to the most recently started running run); 404 when
  there is no running run or no estimate yet.
- The trained model (`ml/artifacts/occupancy-xgb.json` and
  `occupancy-meta.json`) is versioned in git and copied into the Docker image.
  Without it (or without the `ml` packages) the backend refuses to start with a
  clear error; `OCCUPANCY_ENABLED=0` starts it without the estimator, and
  control then uses the fallback rule above. To retrain it see
  [../ml/README.md](../ml/README.md).
- Settings: `OCCUPANCY_ENABLED` (default 1), `OCCUPANCY_POLL_SECONDS` (1),
  `OCCUPANCY_HISTORY_MINUTES` (45, minimum 30), `OCCUPANCY_BACKLOG_STEPS` (5:
  further behind than this the estimator skips to the newest step),
  `OCCUPANCY_RUN_STATES` (`running`), `OCCUPANCY_TIMEZONE` (`Europe/Istanbul`),
  `OCCUPANCY_MODEL_PATH`.
- Without a simulator, `scripts/seed_occupancy_fixture.py` loads a generated
  mock week (`bash ml/make_dataset.sh 1`) into the floor tables:
  `python -m scripts.seed_occupancy_fixture --week ml-s1 --minutes 720`, or
  `--stream 5 --pause 1` with `OCCUPANCY_LOOP=1` to feed steps while the server runs.

The Docker image is built from the repository root (`compose.yaml`) so that
`ml/` ships next to `app/`.

## Simulation ("what if") forecasts

`GET /api/simulation/defaults` and `POST /api/simulation/forecast` return
short-term model predictions for `classroom-1`. They use no database and no
MQTT, never change the live simulation, and always return the same response
for the same request. Full request/response rules are in
[../docs/contracts/simulation-v1.md](../docs/contracts/simulation-v1.md).

The forecast runs on the twin's own model in `app/services/twin_model.py`: a
single well-mixed zone stepped per minute with the exact exponential solution,
plus an open-window air change without heat recovery. It started as a copy of
the simulator's equations but is kept separate on purpose: the simulator stands
in for the physical room and the twin cannot know its internals, so the twin's
parameters may later be tuned against measurements and diverge. The model is
not calibrated; its output is a prediction, not a measurement. Summary counters
use the rounded points (CO2 to 0.1 ppm, temperature to 0.01 C) for minutes
1..N so they match what a chart shows.
