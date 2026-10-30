from __future__ import annotations

from typing import Any

import psycopg
from psycopg.rows import dict_row
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import DATABASE_URL, DB_CONNECT_TIMEOUT, DB_STATEMENT_TIMEOUT_MS

# Schema is managed by Alembic (`alembic upgrade head`, run before uvicorn in the
# Dockerfile). The service no longer applies SQL files at runtime.

# --- SQLAlchemy engine for the product tables (app/models) ---------------------
SQLALCHEMY_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg://", 1)
engine = create_engine(
    SQLALCHEMY_URL,
    pool_pre_ping=True,
    connect_args={
        "connect_timeout": DB_CONNECT_TIMEOUT,
        "options": f"-c statement_timeout={DB_STATEMENT_TIMEOUT_MS}",
    },
)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def get_session():
    """FastAPI dependency: ``def endpoint(db: Session = Depends(get_session))``."""
    with SessionLocal() as session:
        yield session


# --- Raw psycopg path kept for the single-room demo ----------------------------
def _connect():
    return psycopg.connect(
        DATABASE_URL,
        connect_timeout=DB_CONNECT_TIMEOUT,
        options=f"-c statement_timeout={DB_STATEMENT_TIMEOUT_MS}",
        row_factory=dict_row,
    )


def check_database() -> bool:
    """Return whether PostgreSQL accepts a bounded SELECT 1 query."""
    try:
        with psycopg.connect(
            DATABASE_URL,
            connect_timeout=max(1, DB_CONNECT_TIMEOUT),
            options=f"-c statement_timeout={DB_STATEMENT_TIMEOUT_MS}",
        ) as conn:
            with conn.cursor() as cursor:
                cursor.execute("SELECT 1")
                return cursor.fetchone() == (1,)
    except Exception:
        return False


class TelemetryStore:
    """Small psycopg-backed store for ``demo_telemetry``; each operation owns a bounded connection."""

    def __init__(self, connect: Any = _connect):
        self._connect = connect

    def insert(self, telemetry: Any) -> bool:
        with self._connect() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """INSERT INTO demo_telemetry
                       (schema_version, scenario_id, run_id, room_id, sequence,
                        simulated_at, temperature_c, co2_ppm, ventilation_on,
                        last_command_id)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                       ON CONFLICT (run_id, sequence) DO NOTHING
                       RETURNING id""",
                    (
                        telemetry.schema_version,
                        telemetry.scenario_id,
                        telemetry.run_id,
                        telemetry.room_id,
                        telemetry.sequence,
                        telemetry.simulated_at,
                        telemetry.temperature_c,
                        telemetry.co2_ppm,
                        telemetry.ventilation_on,
                        telemetry.last_command_id,
                    ),
                )
                return cursor.fetchone() is not None

    def room_snapshot(self) -> dict[str, Any]:
        with self._connect() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """SELECT id, schema_version, scenario_id, run_id, room_id,
                              sequence, simulated_at, received_at, temperature_c,
                              co2_ppm, ventilation_on, last_command_id
                       FROM demo_telemetry ORDER BY id DESC LIMIT 1"""
                )
                latest = cursor.fetchone()
                if latest is None:
                    return {"latest": None, "history": []}
                cursor.execute(
                    """SELECT id, schema_version, scenario_id, run_id, room_id,
                              sequence, simulated_at, received_at, temperature_c,
                              co2_ppm, ventilation_on, last_command_id
                       FROM demo_telemetry WHERE run_id = %s AND id <= %s
                       ORDER BY id DESC LIMIT 60""",
                    (latest["run_id"], latest["id"]),
                )
                history = list(reversed(cursor.fetchall()))
                return {"latest": latest, "history": history}
