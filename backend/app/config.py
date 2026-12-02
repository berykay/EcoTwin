import os


DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql://ecotwin:ecotwin_local@localhost:5433/ecotwin"
)
MQTT_HOST = os.getenv("MQTT_HOST", "localhost")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
HEALTHCHECK_TIMEOUT = float(os.getenv("HEALTHCHECK_TIMEOUT", "2"))
DB_CONNECT_TIMEOUT = max(1, int(os.getenv("DB_CONNECT_TIMEOUT", "2")))
DB_STATEMENT_TIMEOUT_MS = max(100, int(os.getenv("DB_STATEMENT_TIMEOUT_MS", "3000")))
MQTT_OPERATION_TIMEOUT = max(0.1, float(os.getenv("MQTT_OPERATION_TIMEOUT", "3")))
MQTT_CLIENT_ID = os.getenv("MQTT_CLIENT_ID", "ecotwin-demo-backend")

# --- OccupancyEstimator (backend/app/services/occupancy.py) -------------------
# Set OCCUPANCY_ENABLED=0 to start the API without the background estimator.
OCCUPANCY_ENABLED = os.getenv("OCCUPANCY_ENABLED", "1").lower() not in ("0", "false", "no")
# Wall-clock seconds between checks for a new Simulation Step when idle.
OCCUPANCY_POLL_SECONDS = max(0.1, float(os.getenv("OCCUPANCY_POLL_SECONDS", "1")))
# Simulated minutes of telemetry handed to the predictor (it needs >= 30).
OCCUPANCY_HISTORY_MINUTES = max(30, int(os.getenv("OCCUPANCY_HISTORY_MINUTES", "45")))
# The 60 min forecast (UR-OC-09, Data Age <= 300 s) is computed every N steps and carried in
# between; the nowcast (UR-OC-01, <= 60 s) runs every step and costs about half as much.
OCCUPANCY_FORECAST_EVERY_STEPS = max(1, int(os.getenv("OCCUPANCY_FORECAST_EVERY_STEPS", "5")))
# How many steps behind the newest telemetry the estimator may fall before it skips ahead.
OCCUPANCY_BACKLOG_STEPS = max(0, int(os.getenv("OCCUPANCY_BACKLOG_STEPS", "5")))
# Runs in these states are estimated (comma separated; see app.models.scenario.RUN_STATES).
OCCUPANCY_RUN_STATES = tuple(
    s.strip() for s in os.getenv("OCCUPANCY_RUN_STATES", "running").split(",") if s.strip()
)
# Time zone of the floor; features such as minute_of_day are computed in it (no DST in Türkiye).
OCCUPANCY_TIMEZONE = os.getenv("OCCUPANCY_TIMEZONE", "Europe/Istanbul")
# Path of the XGBoost artifact; empty means ml/artifacts/occupancy-xgb.json.
OCCUPANCY_MODEL_PATH = os.getenv("OCCUPANCY_MODEL_PATH") or None

# --- Twin (backend/app/twin): simulator-v1 ingest, lockstep and control --------
# Set TWIN_ENABLED=0 to start the API without following simulator-v1 runs.
TWIN_ENABLED = os.getenv("TWIN_ENABLED", "1").lower() not in ("0", "false", "no")
# Folder with scenarios/ and fixtures/ (IF-07); the repository's data/ by default, /data in Docker.
_REPO_DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data")
SCENARIO_DATA_DIR = os.getenv("SCENARIO_DATA_DIR") or (_REPO_DATA if os.path.isdir(_REPO_DATA) else "/data")
# Margin in wall-clock seconds, added to the step time T = 60 / Speed-up, that the twin waits for missing
# data messages after a clock (SDD 5.3; must stay below the simulator's 5 s acknowledgement margin).
TWIN_DATA_TIMEOUT_S = max(0.1, float(os.getenv("TWIN_DATA_TIMEOUT_S", "1.0")))
# Margin in wall-clock seconds added to the step time T while waiting for the next clock.
TWIN_CLOCK_MARGIN_S = max(0.1, float(os.getenv("TWIN_CLOCK_MARGIN_S", "3.0")))
# The twin calls the OccupancyEstimator on every completed step; OCCUPANCY_LOOP=1 also starts the
# old polling loop (for the seed script, which writes telemetry without a simulator).
OCCUPANCY_LOOP = os.getenv("OCCUPANCY_LOOP", "0").lower() in ("1", "true", "yes")
