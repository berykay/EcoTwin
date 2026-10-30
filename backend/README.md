# EcoTwin Backend

FastAPI demo service for one room. It consumes QoS 1 telemetry from
`ecotwin/demo/telemetry`, stores validated observations in PostgreSQL, exposes
the latest run and its last 60 observations, and publishes QoS 1 ventilation
commands to `ecotwin/demo/commands/demo-room`.

## Run locally on Windows

```powershell
cd C:\Users\Berkay\Desktop\EcoTwin\backend
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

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
- `POST /api/demo/ventilation` accepts `{"enabled": true|false}` and returns
  HTTP 202 after the broker acknowledges a non-retained QoS 1 publish. It does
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
