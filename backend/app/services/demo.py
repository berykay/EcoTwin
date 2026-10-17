from __future__ import annotations

import json
import logging
import threading
import uuid
from datetime import datetime, timezone
from typing import Any

import paho.mqtt.client as mqtt

from app.config import (
    MQTT_CLIENT_ID,
    MQTT_HOST,
    MQTT_OPERATION_TIMEOUT,
    MQTT_PORT,
)
from app.db import TelemetryStore
from app.schemas.demo import decode_telemetry

logger = logging.getLogger(__name__)
TELEMETRY_TOPIC = "ecotwin/demo/telemetry"
COMMAND_TOPIC = "ecotwin/demo/commands/demo-room"
MAX_TELEMETRY_BYTES = 16 * 1024


class BrokerUnavailable(Exception):
    pass


class DemoService:
    def __init__(self, store: TelemetryStore | None = None, client: Any | None = None):
        self.store = store or TelemetryStore()
        self.client = client or mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2,
            client_id=MQTT_CLIENT_ID,
            protocol=mqtt.MQTTv311,
        )
        self.connected = threading.Event()
        self._started = False
        self.client.socket_timeout = MQTT_OPERATION_TIMEOUT
        self.client.on_connect = self._on_connect
        self.client.on_disconnect = self._on_disconnect
        self.client.on_message = self._on_message

    def start(self) -> None:
        if self._started:
            return
        self._started = True
        try:
            self.client.connect_async(MQTT_HOST, MQTT_PORT, keepalive=30)
            self.client.loop_start()
        except Exception:
            logger.exception("Could not start demo MQTT subscriber; Paho will be retried on next app start")

    def stop(self) -> None:
        if not self._started:
            return
        self._started = False
        try:
            self.client.disconnect()
        except Exception:
            logger.debug("MQTT disconnect failed during shutdown", exc_info=True)
        try:
            self.client.loop_stop()
        except Exception:
            logger.debug("MQTT loop stop failed during shutdown", exc_info=True)
        self.connected.clear()

    def _on_connect(self, client, userdata, flags, reason_code, properties=None):
        try:
            success = int(reason_code) == 0
        except (TypeError, ValueError):
            success = getattr(reason_code, "value", 1) == 0
        if not success:
            self.connected.clear()
            logger.warning("Demo MQTT connection rejected: %s", reason_code)
            return
        self.connected.set()
        try:
            result, _mid = client.subscribe(TELEMETRY_TOPIC, qos=1)
            if result != mqtt.MQTT_ERR_SUCCESS:
                logger.warning("Could not subscribe to demo telemetry (rc=%s)", result)
        except Exception:
            logger.exception("Could not subscribe to demo telemetry")

    def _on_disconnect(self, client, userdata, disconnect_flags, reason_code, properties=None):
        self.connected.clear()

    def _on_message(self, client, userdata, message):
        try:
            if getattr(message, "retain", False):
                logger.warning("Ignoring retained demo telemetry")
                return
            if len(message.payload) > MAX_TELEMETRY_BYTES:
                logger.warning("Ignoring oversized demo telemetry message")
                return
            telemetry = decode_telemetry(message.payload)
            self.store.insert(telemetry)
        except Exception:
            # Bad messages and temporary database failures must not escape Paho's callback.
            logger.exception("Rejected or could not persist demo telemetry")

    def publish_ventilation(self, enabled: bool) -> str:
        if not self.connected.is_set():
            raise BrokerUnavailable("MQTT broker is not connected")
        command_id = str(uuid.uuid4())
        payload = {
            "schema_version": 1,
            "room_id": "demo-room",
            "command_id": command_id,
            "enabled": enabled,
        }
        try:
            info = self.client.publish(
                COMMAND_TOPIC,
                json.dumps(payload, separators=(",", ":")),
                qos=1,
                retain=False,
            )
            if info.rc != mqtt.MQTT_ERR_SUCCESS:
                raise BrokerUnavailable("MQTT publish was rejected")
            info.wait_for_publish(timeout=MQTT_OPERATION_TIMEOUT)
            if not info.is_published():
                raise BrokerUnavailable("MQTT publish acknowledgement timed out")
        except BrokerUnavailable:
            raise
        except Exception as exc:
            raise BrokerUnavailable("MQTT publish failed") from exc
        return command_id

    def snapshot(self) -> dict[str, Any]:
        data = self.store.room_snapshot()
        latest = data["latest"]
        now = datetime.now(timezone.utc)
        stale = True
        if latest is not None:
            received = latest["received_at"]
            if received.tzinfo is None:
                received = received.replace(tzinfo=timezone.utc)
            stale = (now - received.astimezone(timezone.utc)).total_seconds() > 10
        return {
            "room_id": "demo-room",
            "name": "Örnek Derslik",
            "demo": True,
            "latest": _serialize_row(latest) if latest is not None else None,
            "history": [_serialize_row(row) for row in data["history"]],
            "stale": stale,
        }


def _serialize_row(row: dict[str, Any]) -> dict[str, Any]:
    result = dict(row)
    result.pop("id", None)
    for key in ("simulated_at", "received_at"):
        value = result.get(key)
        if isinstance(value, datetime):
            if value.tzinfo is None:
                value = value.replace(tzinfo=timezone.utc)
            result[key] = value.astimezone(timezone.utc).isoformat()
    return result
