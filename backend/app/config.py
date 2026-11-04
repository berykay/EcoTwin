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
