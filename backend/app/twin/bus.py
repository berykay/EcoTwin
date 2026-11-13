"""MQTT client of the twin: MQTT 3.1.1, QoS 1, no retain, clean session (contract section 3)."""

from __future__ import annotations

import json
import logging
import threading
import uuid
from typing import Callable

import paho.mqtt.client as mqtt

log = logging.getLogger(__name__)

Handler = Callable[[str, bytes], None]


def encode(body: dict) -> bytes:
    return json.dumps(body, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


class MqttBus:
    """Delivers (topic, payload) to the handlers whose filter matches; subscriptions survive reconnects.

    Handlers run on paho's network thread, so they must only hand the message on.
    """

    def __init__(self, host: str, port: int, client_id: str | None = None):
        self._host, self._port = host, port
        self._lock = threading.Lock()
        self._subscriptions: list[tuple[str, Handler]] = []
        self.connected = threading.Event()
        self._client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                                   client_id=client_id or f"ecotwin-twin-{uuid.uuid4().hex[:8]}",
                                   protocol=mqtt.MQTTv311, clean_session=True)
        # A step of 9 Rooms has about 130 messages; the default of 20 in flight would slow a run.
        self._client.max_inflight_messages_set(1000)
        self._client.reconnect_delay_set(min_delay=1, max_delay=30)
        self._client.on_connect = self._on_connect
        self._client.on_disconnect = self._on_disconnect
        self._client.on_message = self._on_message

    def start(self) -> None:
        self._client.connect_async(self._host, self._port, keepalive=30)
        self._client.loop_start()

    def stop(self) -> None:
        try:
            self._client.disconnect()
        finally:
            self._client.loop_stop()

    def subscribe(self, topic_filter: str, handler: Handler) -> None:
        with self._lock:
            self._subscriptions.append((topic_filter, handler))
        if self.connected.is_set():
            self._client.subscribe(topic_filter, qos=1)

    def publish(self, topic: str, body: dict) -> bool:
        info = self._client.publish(topic, encode(body), qos=1, retain=False)
        if info.rc != mqtt.MQTT_ERR_SUCCESS:
            log.warning("message on %s was not queued: rc=%s", topic, info.rc)
            return False
        return True

    def _on_connect(self, client, _userdata, _flags, reason_code, _properties) -> None:
        if reason_code.is_failure:
            log.error("MQTT connection refused: %s", reason_code)
            return
        with self._lock:
            filters = sorted({f for f, _ in self._subscriptions})
        for topic_filter in filters:
            client.subscribe(topic_filter, qos=1)
        self.connected.set()
        log.info("twin connected to MQTT %s:%s", self._host, self._port)

    def _on_disconnect(self, _client, _userdata, _flags, reason_code, _properties) -> None:
        self.connected.clear()
        log.warning("twin disconnected from MQTT: %s", reason_code)

    def _on_message(self, _client, _userdata, message) -> None:
        if message.retain:
            return
        with self._lock:
            targets = [h for f, h in self._subscriptions if mqtt.topic_matches_sub(f, message.topic)]
        for handler in targets:
            try:
                handler(message.topic, message.payload)
            except Exception:  # one bad handler must not stop the network thread
                log.exception("handler failed for %s", message.topic)
