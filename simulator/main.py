"""Simulator entry point.

SIM_MODE selects what runs: ``demo`` (default) is the deterministic single-room
demonstration over MQTT; ``v1`` is the full-floor simulator of
docs/contracts/simulator-v1.md as a free run (free_run.py): physics, sensor noise
and the MQTT messages IF-01 to IF-04, without lockstep with EcoTwin yet.

Environment of v1: SIM_SCENARIO (mock-w46), SIM_RUN_ID (free-<scenario>),
SIM_SPEED_UP (60, from 1 to 600), SIM_START_AT (00:00: time of the first day
from which messages are published; earlier steps run without waiting),
SIM_NOISE_SEED (42), SIM_DATA_DIR (the repository's data/),
SIM_CONNECT_TIMEOUT (10 s), MQTT_HOST, MQTT_PORT.
"""

import json
import logging
import os
import signal
import sys
import threading
import time
from pathlib import Path

import paho.mqtt.client as mqtt

from free_run import MqttPublisher, free_run
from generators.evaluation_log import log_path
from generators.telemetry import TelemetryGenerator
from scenarios.loader import DEFAULT_DATA_DIR, ScenarioError, load_scenario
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


def read_start_at(value):
    """Step of 'HH:MM' on the first day of the Scenario (one step = one minute)."""
    try:
        hours, minutes = (int(part) for part in value.split(":"))
    except ValueError as exc:
        raise ValueError(f"SIM_START_AT must look like 07:30, got {value!r}") from exc
    if not (0 <= hours < 24 and 0 <= minutes < 60):
        raise ValueError(f"SIM_START_AT must be a time of day, got {value!r}")
    return hours * 60 + minutes


def run_v1():
    """Full-floor free run; returns the exit code (0 done, 1 no broker, 2 bad settings)."""
    scenario_id = os.getenv("SIM_SCENARIO", "mock-w46")
    run_id = os.getenv("SIM_RUN_ID", f"free-{scenario_id}")
    data_dir = Path(os.getenv("SIM_DATA_DIR", DEFAULT_DATA_DIR))
    host = os.getenv("MQTT_HOST", "localhost")
    port = int(os.getenv("MQTT_PORT", "1883"))
    try:
        speed_up = int(os.getenv("SIM_SPEED_UP", "60"))
        publish_from_step = read_start_at(os.getenv("SIM_START_AT", "00:00"))
        noise_seed = int(os.getenv("SIM_NOISE_SEED", "42"))
        connect_timeout = float(os.getenv("SIM_CONNECT_TIMEOUT", "10"))
        if not 1 <= speed_up <= 600:
            raise ValueError("SIM_SPEED_UP must be from 1 to 600")
        scenario = load_scenario(scenario_id, data_dir)
    except (ValueError, ScenarioError) as exc:
        logging.error("%s", exc)
        return 2

    connected = threading.Event()

    def on_connect(_client, _userdata, _flags, reason_code, _properties):
        if not reason_code.is_failure:
            connected.set()

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"ecotwin-sim-{run_id}")
    client.on_connect = on_connect
    client.connect_async(host, port, keepalive=30)
    client.loop_start()
    if not connected.wait(connect_timeout):
        logging.error("could not connect to the MQTT broker at %s:%s", host, port)
        client.loop_stop()
        return 1

    publisher = MqttPublisher(client)
    path = log_path(data_dir, run_id)
    logging.info("free run %s of %s at speed-up %d; truth goes to %s", run_id, scenario_id, speed_up, path)
    try:
        steps = free_run(scenario, run_id, publisher, path, speed_up=speed_up, noise_seed=noise_seed,
                         publish_from_step=publish_from_step)
        publisher.flush()
    finally:
        client.disconnect()
        client.loop_stop()
    logging.info("free run %s finished after %d steps", run_id, steps)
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
