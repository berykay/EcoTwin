"""Stores what the full-floor simulator publishes and serves the latest state per Room.

Subscribes to IF-01 telemetry and IF-02 device messages of every run
(ecotwin/v1/<run_id>/telemetry/<room_id>, .../actuators/<room_id>). Only sensor
readings arrive here: the simulator's true values never leave the simulator.
"""

from __future__ import annotations

import logging
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import paho.mqtt.client as mqtt
import psycopg
from psycopg.rows import dict_row

from app.config import DATABASE_URL, DB_CONNECT_TIMEOUT, DB_STATEMENT_TIMEOUT_MS, MQTT_HOST, MQTT_PORT
from app.schemas.floor import FloorActuators, FloorTelemetry

logger = logging.getLogger(__name__)
SUBSCRIPTIONS = ("ecotwin/v1/+/telemetry/+", "ecotwin/v1/+/actuators/+")
MIGRATION_FILE = Path(__file__).resolve().parents[2] / "migrations" / "002_floor.sql"
MAX_MESSAGE_BYTES = 16 * 1024
STALE_AFTER_S = 10


def _connect():
    return psycopg.connect(
        DATABASE_URL,
        connect_timeout=DB_CONNECT_TIMEOUT,
        options=f"-c statement_timeout={DB_STATEMENT_TIMEOUT_MS}",
        row_factory=dict_row,
        autocommit=True,
    )


class FloorStore:
    """One row per (run, room, step).

    Keeps one connection open (the simulator sends 18 messages per simulated
    minute) and opens a new one if the database dropped it. The lock lets the
    MQTT thread and API requests take turns on it.
    """

    def __init__(self, connect: Any = _connect):
        self._connect = connect
        self._lock = threading.Lock()
        self._conn = None

    def _execute(self, sql: str, params: tuple = ()) -> list[dict]:
        with self._lock:
            for attempt in (1, 2):
                try:
                    if self._conn is None or self._conn.closed:
                        self._conn = self._connect()
                        self._conn.execute(MIGRATION_FILE.read_text(encoding="utf-8"))
                    cursor = self._conn.execute(sql, params)
                    return cursor.fetchall() if cursor.description else []
                except psycopg.OperationalError:
                    self._conn = None          # connection lost: retry once with a new one
                    if attempt == 2:
                        raise
        return []

    def save_telemetry(self, msg: FloorTelemetry) -> None:
        r = msg.readings()
        self._execute(
            """INSERT INTO floor_room_steps (run_id, room_id, step, simulated_at, temperature_c,
                   relative_humidity_pct, co2_ppm, pm25_ugm3)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
               ON CONFLICT (run_id, room_id, step) DO UPDATE SET
                   temperature_c = EXCLUDED.temperature_c,
                   relative_humidity_pct = EXCLUDED.relative_humidity_pct,
                   co2_ppm = EXCLUDED.co2_ppm,
                   pm25_ugm3 = EXCLUDED.pm25_ugm3""",
            (msg.run_id, msg.room_id, msg.step, msg.simulated_at, r.get("temperature_c"),
             r.get("relative_humidity_pct"), r.get("co2_ppm"), r.get("pm25_ugm3")),
        )

    def save_actuators(self, msg: FloorActuators) -> None:
        ac, vent, purifier = msg.device("ac"), msg.device("vent"), msg.device("purifier")
        self._execute(
            """INSERT INTO floor_room_steps (run_id, room_id, step, simulated_at, window_state,
                   ac_state, ac_setpoint_c, vent_state, purifier_state, energy_wh)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
               ON CONFLICT (run_id, room_id, step) DO UPDATE SET
                   window_state = EXCLUDED.window_state,
                   ac_state = EXCLUDED.ac_state,
                   ac_setpoint_c = EXCLUDED.ac_setpoint_c,
                   vent_state = EXCLUDED.vent_state,
                   purifier_state = EXCLUDED.purifier_state,
                   energy_wh = EXCLUDED.energy_wh""",
            (msg.run_id, msg.room_id, msg.step, msg.simulated_at, msg.window_state,
             ac.operating_state if ac else None, ac.setpoint_c if ac else None,
             vent.operating_state if vent else None,
             purifier.operating_state if purifier else None,
             sum(a.energy_wh for a in msg.actuators)),
        )

    def latest_rooms(self) -> tuple[str | None, list[dict]]:
        """(run_id of the newest run, latest row with readings of every Room of that run)."""
        newest = self._execute("SELECT run_id FROM floor_room_steps ORDER BY id DESC LIMIT 1")
        if not newest:
            return None, []
        run_id = newest[0]["run_id"]
        rows = self._execute(
            """SELECT DISTINCT ON (room_id) room_id, step, simulated_at, received_at,
                      temperature_c, relative_humidity_pct, co2_ppm, pm25_ugm3, window_state,
                      ac_state, ac_setpoint_c, vent_state, purifier_state, energy_wh
               FROM floor_room_steps
               WHERE run_id = %s AND temperature_c IS NOT NULL
               ORDER BY room_id, step DESC""",
            (run_id,),
        )
        return run_id, rows

    def room_history(self, room_id: str, minutes: int) -> tuple[str | None, list[dict]]:
        """(run_id, the last `minutes` steps with readings of one Room of the newest run), oldest first."""
        newest = self._execute("SELECT run_id FROM floor_room_steps ORDER BY id DESC LIMIT 1")
        if not newest:
            return None, []
        run_id = newest[0]["run_id"]
        rows = self._execute(
            """SELECT step, simulated_at, temperature_c, relative_humidity_pct, co2_ppm,
                      pm25_ugm3, window_state, ac_state, vent_state, purifier_state
               FROM floor_room_steps
               WHERE run_id = %s AND room_id = %s AND temperature_c IS NOT NULL
               ORDER BY step DESC LIMIT %s""",
            (run_id, room_id, minutes),
        )
        return run_id, list(reversed(rows))


class FloorService:
    """MQTT subscriber that writes simulator messages into the FloorStore."""

    def __init__(self, store: FloorStore | None = None, client: Any | None = None):
        self.store = store or FloorStore()
        self.client = client or mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                                            client_id="ecotwin-floor-backend",
                                            protocol=mqtt.MQTTv311)
        self.client.on_connect = self._on_connect
        self.client.on_message = self._on_message

    def start(self) -> None:
        try:
            self.client.connect_async(MQTT_HOST, MQTT_PORT, keepalive=30)
            self.client.loop_start()
        except Exception:
            logger.exception("Could not start the floor MQTT subscriber")

    def stop(self) -> None:
        try:
            self.client.disconnect()
            self.client.loop_stop()
        except Exception:
            logger.debug("Floor MQTT shutdown failed", exc_info=True)

    def _on_connect(self, client, userdata, flags, reason_code, properties=None):
        if getattr(reason_code, "is_failure", False):
            logger.warning("Floor MQTT connection rejected: %s", reason_code)
            return
        for topic in SUBSCRIPTIONS:
            client.subscribe(topic, qos=1)

    def _on_message(self, client, userdata, message):
        try:
            if getattr(message, "retain", False) or len(message.payload) > MAX_MESSAGE_BYTES:
                return
            parts = message.topic.split("/")      # ecotwin/v1/<run_id>/<kind>/<room_id>
            if len(parts) != 5:
                return
            run_id, kind, room_id = parts[2], parts[3], parts[4]
            if kind == "telemetry":
                msg = FloorTelemetry.model_validate_json(message.payload)
            elif kind == "actuators":
                msg = FloorActuators.model_validate_json(message.payload)
            else:
                return
            if (msg.run_id, msg.room_id) != (run_id, room_id):
                logger.warning("Ignoring message whose topic and body disagree: %s", message.topic)
                return
            if kind == "telemetry":
                self.store.save_telemetry(msg)
            else:
                self.store.save_actuators(msg)
        except Exception:
            # Bad messages and database failures must not escape Paho's callback.
            logger.exception("Rejected or could not store floor message on %s", message.topic)

    def snapshot(self) -> dict[str, Any]:
        """Latest reading of every Room of the newest run, for GET /api/floor."""
        run_id, rows = self.store.latest_rooms()
        now = datetime.now(timezone.utc)
        rooms = []
        for row in rows:
            room = dict(row)
            received = room.pop("received_at")
            room["stale"] = (now - received).total_seconds() > STALE_AFTER_S
            room["simulated_at"] = room["simulated_at"].isoformat()
            rooms.append(room)
        return {"run_id": run_id, "rooms": rooms}

    def history(self, room_id: str, minutes: int) -> dict[str, Any]:
        """Readings of one Room over the last `minutes` simulated minutes."""
        run_id, rows = self.store.room_history(room_id, minutes)
        readings = []
        for row in rows:
            reading = dict(row)
            reading["simulated_at"] = reading["simulated_at"].isoformat()
            readings.append(reading)
        return {"run_id": run_id, "room_id": room_id, "readings": readings}
