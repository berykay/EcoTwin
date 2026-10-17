# EcoTwin Backend

Minimal FastAPI service skeleton. It exposes independent liveness and dependency readiness endpoints.

## Yerel çalıştırma (Windows)

```powershell
cd C:\Users\Berkay\Desktop\EcoTwin\backend
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Liveness: `GET http://localhost:8000/api/health`

Readiness PostgreSQL üzerinde gerçek `SELECT 1` sorgusu, MQTT broker'ından gerçek CONNACK yanıtı bekler: `GET http://localhost:8000/api/health/ready`. Bağımlılık adresleri `DATABASE_URL`, `MQTT_HOST` ve `MQTT_PORT` ortam değişkenleriyle ayarlanır. Varsayılanlar yerel geliştirme içindir.

## Kontroller

```powershell
pytest
```

Testler dış servis kullanmadan bağımlılık kontrollerini taklit eder.
