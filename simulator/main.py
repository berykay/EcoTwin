"""MQTT connection skeleton. Does not generate physical or sensor data."""

import logging
import os
import signal
import threading

import paho.mqtt.client as mqtt

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
stop = threading.Event()


def on_connect(client, userdata, flags, reason_code, properties):
    if reason_code.is_failure:
        logging.error("MQTT connection refused: %s", reason_code)
        return
    logging.info("Simulator skeleton connected to MQTT. Physical models are not implemented.")


def on_disconnect(client, userdata, flags, reason_code, properties):
    logging.info("MQTT disconnected: %s", reason_code)


def main():
    host = os.getenv("MQTT_HOST", "localhost")
    port = int(os.getenv("MQTT_PORT", "1883"))
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.on_connect = on_connect
    client.on_disconnect = on_disconnect
    client.reconnect_delay_set(min_delay=1, max_delay=30)
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    client.connect_async(host, port, keepalive=30)
    client.loop_start()
    logging.info("Connecting to MQTT at %s:%s", host, port)
    try:
        stop.wait()
    finally:
        client.disconnect()
        client.loop_stop()


if __name__ == "__main__":
    main()
