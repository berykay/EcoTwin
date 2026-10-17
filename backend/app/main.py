from fastapi import FastAPI
from fastapi.responses import JSONResponse

from app.db import check_database
from app.mqtt import check_mqtt

app = FastAPI(title="EcoTwin Backend", version="0.1.0")


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "ecotwin-backend"}


@app.get("/api/health/ready")
def readiness():
    database_ok = check_database()
    mqtt_ok = check_mqtt()
    status = "ok" if database_ok and mqtt_ok else "degraded"
    body = {
        "status": status,
        "database": "ok" if database_ok else "unavailable",
        "mqtt": "ok" if mqtt_ok else "unavailable",
    }
    return JSONResponse(body, status_code=200 if status == "ok" else 503)
