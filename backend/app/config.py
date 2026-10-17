import os


DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql://ecotwin:ecotwin_local@localhost:5433/ecotwin"
)
MQTT_HOST = os.getenv("MQTT_HOST", "localhost")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
HEALTHCHECK_TIMEOUT = float(os.getenv("HEALTHCHECK_TIMEOUT", "2"))
