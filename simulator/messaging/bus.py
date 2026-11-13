"""Message bus of the simulator: an MQTT client in a run, an in-memory bus in tests.

Both deliver (topic, payload bytes) to every callback whose topic filter
matches, publish JSON bodies at QoS 1 without retain (contract section 3) and
accept MQTT wildcards (+, #) in filters.
"""

import json
import logging
import threading
import uuid

import paho.mqtt.client as mqtt

log = logging.getLogger(__name__)


def encode(body):
    """Compact UTF-8 JSON of a message body."""
    return json.dumps(body, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


class InMemoryBus:
    """Synchronous in-process bus for tests.

    publish() delivers at once, in the caller's thread. duplicate_every=n
    delivers every n-th message twice, as QoS 1 may do.
    """

    def __init__(self, duplicate_every=0):
        self._lock = threading.Lock()
        self._subscriptions = []
        self._duplicate_every = duplicate_every
        self._count = 0
        self.published = []

    def subscribe(self, topic_filter, callback):
        with self._lock:
            self._subscriptions.append((topic_filter, callback))

    def publish(self, topic, body):
        payload = encode(body)
        with self._lock:
            self._count += 1
            times = 2 if self._duplicate_every and self._count % self._duplicate_every == 0 else 1
            self.published.append((topic, payload))
            targets = [cb for f, cb in self._subscriptions if mqtt.topic_matches_sub(f, topic)]
        for _ in range(times):
            for callback in targets:
                callback(topic, payload)


class MqttBus:
    """paho-mqtt client: MQTT 3.1.1, QoS 1, no retain, clean session.

    Subscriptions are renewed after every reconnect; retained messages are ignored.
    """

    def __init__(self, host, port, client_id=None):
        self._host, self._port = host, port
        self._lock = threading.Lock()
        self._subscriptions = []
        self.connected = threading.Event()
        self._client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2,
            client_id=client_id or f"ecotwin-sim-{uuid.uuid4().hex[:8]}",
            protocol=mqtt.MQTTv311,
            clean_session=True,
        )
        # A step of 9 Rooms has about 130 messages; the default of 20 in flight
        # would hold a run at Speed-up 600 back.
        self._client.max_inflight_messages_set(1000)
        self._client.reconnect_delay_set(min_delay=1, max_delay=30)
        self._client.on_connect = self._on_connect
        self._client.on_disconnect = self._on_disconnect
        self._client.on_message = self._on_message

    def start(self, timeout=10.0):
        self._client.connect_async(self._host, self._port, keepalive=30)
        self._client.loop_start()
        if not self.connected.wait(timeout):
            self.stop()
            raise ConnectionError(f"no MQTT connection to {self._host}:{self._port}")

    def stop(self):
        self._client.disconnect()
        self._client.loop_stop()

    def subscribe(self, topic_filter, callback):
        with self._lock:
            self._subscriptions.append((topic_filter, callback))
        if self.connected.is_set():
            self._client.subscribe(topic_filter, qos=1)

    def publish(self, topic, body):
        info = self._client.publish(topic, encode(body), qos=1, retain=False)
        if info.rc != mqtt.MQTT_ERR_SUCCESS:
            log.warning("message on %s was not queued: rc=%s", topic, info.rc)
        return info

    def _on_connect(self, client, _userdata, _flags, reason_code, _properties):
        if reason_code.is_failure:
            log.error("MQTT connection refused: %s", reason_code)
            return
        with self._lock:
            filters = sorted({f for f, _ in self._subscriptions})
        for topic_filter in filters:
            client.subscribe(topic_filter, qos=1)
        self.connected.set()

    def _on_disconnect(self, _client, _userdata, _flags, reason_code, _properties):
        self.connected.clear()
        log.info("MQTT disconnected: %s", reason_code)

    def _on_message(self, _client, _userdata, message):
        if message.retain:
            log.warning("ignored retained message on %s", message.topic)
            return
        with self._lock:
            targets = [cb for f, cb in self._subscriptions
                       if mqtt.topic_matches_sub(f, message.topic)]
        for callback in targets:
            try:
                callback(message.topic, message.payload)
            except Exception:  # one bad handler must not stop the network thread
                log.exception("handler failed for %s", message.topic)
