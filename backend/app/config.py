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
