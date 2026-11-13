# Build context is the repository root (see compose.yaml), because the backend
# imports the occupancy predictor from ml/ and loads ml/artifacts/occupancy-xgb.json.
FROM python:3.11-slim

WORKDIR /app
COPY backend/requirements.txt ./requirements.txt
COPY ml/requirements.txt ./ml-requirements.txt
RUN pip install --no-cache-dir -r requirements.txt -r ml-requirements.txt
COPY backend/app ./app
COPY backend/migrations ./migrations
COPY backend/alembic.ini .
COPY backend/alembic ./alembic
COPY backend/scripts ./scripts
# ml/ sits next to app/ so `from ml.predictor import OccupancyPredictor` works as
# in the repository. ml/artifacts/ is git-ignored: train the model first
# (python -m ml.training.train) or the estimator stays disabled with a warning.
COPY ml ./ml
EXPOSE 8000
# Apply pending migrations, then serve. Compose only starts this container once
# the database is healthy, so "upgrade head" sees a reachable PostgreSQL.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 8000"]
