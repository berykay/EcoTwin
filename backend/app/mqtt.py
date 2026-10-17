import threading
import uuid

import paho.mqtt.client as mqtt

from app.config import HEALTHCHECK_TIMEOUT, MQTT_HOST, MQTT_PORT


def check_mqtt() -> bool:
    """Connect to the broker and wait for CONNACK, then close the client."""
    connected = threading.Event()
    result = {"ok": False}

    def on_connect(client, userdata, flags, reason_code, properties=None):
        result["ok"] = reason_code == 0
        connected.set()

    client = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2,
        client_id=f"ecotwin-health-{uuid.uuid4().hex[:12]}",
        protocol=mqtt.MQTTv311,
    )
    client.socket_timeout = HEALTHCHECK_TIMEOUT
    client.on_connect = on_connect
    try:
        client.connect(MQTT_HOST, MQTT_PORT, keepalive=5)
        client.loop_start()
        connected.wait(HEALTHCHECK_TIMEOUT)
        return result["ok"]
    except Exception:
        return False
    finally:
        try:
            client.disconnect()
        except Exception:
            pass
        try:
            client.loop_stop()
        except Exception:
            pass
