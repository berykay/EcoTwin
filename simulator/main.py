"""Simulator entry point.

SIM_MODE selects what runs: ``demo`` (default) is the deterministic single-room
demonstration over MQTT; ``v1`` is the full-floor simulator of
docs/contracts/simulator-v1.md (runner.py). It waits for run control on
ecotwin/v1/control and runs Twin Runs and Baseline Runs.

Environment of v1: MQTT_HOST, MQTT_PORT, SIM_DATA_DIR (the repository's data/),
SIM_ACK_TIMEOUT_S (5), SIM_COMMAND_TIMEOUT_S (2), SIM_CONNECT_TIMEOUT_S (10).
"""

import json
import logging
import os
import signal
import sys
import threading
import time

import paho.mqtt.client as mqtt

from generators.telemetry import TelemetryGenerator
from scenarios.demo_v1 import COMMAND_TOPIC, TELEMETRY_TOPIC

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
stop_event = threading.Event()
connected_event = threading.Event()

SIM_MODES = ("demo", "v1")


def read_mode(value):
    """Return the simulator mode named by SIM_MODE; empty or unset means demo."""
    mode = (value or "demo").strip().lower()
    if mode not in SIM_MODES:
        raise ValueError(f"SIM_MODE must be one of {', '.join(SIM_MODES)}, got {value!r}")
    return mode


def read_interval(value):
    """Return a safe positive simulator interval in seconds."""
    try:
        interval = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("DEMO_INTERVAL_SECONDS must be a number") from exc
    if not 0.1 <= interval <= 3600:
        raise ValueError("DEMO_INTERVAL_SECONDS must be between 0.1 and 3600")
    return interval


def run_v1():
    """Full-floor simulator; returns the exit code (0 stopped, 1 no broker, 2 bad settings)."""
    from pathlib import Path

    from messaging.bus import MqttBus
    from messaging.lockstep import Timeouts
    from runner import Server
    from scenarios.loader import DEFAULT_DATA_DIR

    host = os.getenv("MQTT_HOST", "localhost")
    try:
        port = int(os.getenv("MQTT_PORT", "1883"))
        timeouts = Timeouts(ack_s=float(os.getenv("SIM_ACK_TIMEOUT_S", "5")),
                            commands_s=float(os.getenv("SIM_COMMAND_TIMEOUT_S", "2")))
        connect_timeout = float(os.getenv("SIM_CONNECT_TIMEOUT_S", "10"))
    except ValueError as exc:
        logging.error("SIM_MODE=v1: bad setting: %s", exc)
        return 2
    bus = MqttBus(host, port)
    server = Server(bus, Path(os.getenv("SIM_DATA_DIR", DEFAULT_DATA_DIR)), timeouts)
    signal.signal(signal.SIGTERM, lambda *_: server.stop())
    signal.signal(signal.SIGINT, lambda *_: server.stop())
    try:
        bus.start(connect_timeout)
    except ConnectionError as exc:
        logging.error("SIM_MODE=v1: %s", exc)
        return 1
    logging.info("SIM_MODE=v1: waiting for run control on ecotwin/v1/control at %s:%s", host, port)
    try:
        server.serve_forever()
    finally:
        bus.stop()
    return 0


def main():
    try:
        mode = read_mode(os.getenv("SIM_MODE"))
    except ValueError as exc:
        logging.error("%s", exc)
        return 2
    if mode == "v1":
        return run_v1()
    run_demo()
    return 0


def run_demo():
    host = os.getenv("MQTT_HOST", "localhost")
    port = int(os.getenv("MQTT_PORT", "1883"))
    interval = read_interval(os.getenv("DEMO_INTERVAL_SECONDS", "2"))
    generator = TelemetryGenerator()

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    # The loop only publishes while connected; these limits also bound the
    # small race where a disconnect happens just after that check.
    client.max_inflight_messages_set(1)
    client.max_queued_messages_set(1)

    def on_connect(mqtt_client, _userdata, _flags, reason_code, _properties):
        if reason_code.is_failure:
            connected_event.clear()
            logging.error("MQTT connection refused: %s", reason_code)
            return
        connected_event.set()
        result, _mid = mqtt_client.subscribe(COMMAND_TOPIC, qos=1)
        if result != mqtt.MQTT_ERR_SUCCESS:
            logging.error("Could not subscribe to %s: rc=%s", COMMAND_TOPIC, result)
        else:
            logging.info("Connected; subscribed to %s at QoS 1", COMMAND_TOPIC)

    def on_disconnect(_mqtt_client, _userdata, _flags, reason_code, _properties):
        connected_event.clear()
        logging.info("MQTT disconnected: %s", reason_code)

    def on_message(_mqtt_client, _userdata, message):
        if message.retain:
            logging.warning("Ignored retained command on %s", message.topic)
            return
        result = generator.apply_command(message.payload)
        if result == "applied":
            logging.info("Applied ventilation command %s", generator.room.last_command_id)
        elif result == "duplicate":
            logging.debug("Ignored duplicate ventilation command")
        elif result == "conflict":
            logging.warning("Ignored command id reused with a different setting")
        else:
            logging.warning("Ignored malformed command on %s", message.topic)

    client.on_connect = on_connect
    client.on_disconnect = on_disconnect
    client.on_message = on_message
    client.reconnect_delay_set(min_delay=1, max_delay=30)
    signal.signal(signal.SIGTERM, lambda *_: stop_event.set())
    signal.signal(signal.SIGINT, lambda *_: stop_event.set())
    client.connect_async(host, port, keepalive=30)
    client.loop_start()
    logging.info("Connecting to MQTT at %s:%s", host, port)
    deadline = time.monotonic() + interval
    try:
        while not stop_event.is_set():
            remaining = max(0, deadline - time.monotonic())
            if stop_event.wait(remaining):
                break
            payload = generator.advance()
            if connected_event.is_set():
                info = client.publish(
                    TELEMETRY_TOPIC,
                    json.dumps(payload, separators=(",", ":")),
                    qos=1,
                    retain=False,
                )
                if info.rc != mqtt.MQTT_ERR_SUCCESS:
                    logging.warning("Telemetry was not queued: rc=%s", info.rc)
            deadline += interval
            # Do not try to catch up with a burst after a long process pause.
            if deadline < time.monotonic():
                deadline = time.monotonic() + interval
    finally:
        client.disconnect()
        client.loop_stop()


if __name__ == "__main__":
    sys.exit(main())
