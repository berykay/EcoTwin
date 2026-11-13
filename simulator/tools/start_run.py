"""Start a run of the full-floor simulator over MQTT and follow its status (IF-06).

    python -m tools.start_run --run-id twin-1                       # Twin Run of mock-w46 at 600x
    python -m tools.start_run --run-id base-1 --type baseline

A Twin Run waits for EcoTwin at every step; without one it runs disconnected.
Start tools.fake_twin with the same run id in another terminal to acknowledge
the steps. Ctrl+C sends a stop request.
"""

import argparse
import json
import logging
import os
import threading
import uuid

from messaging import messages, topics
from messaging.bus import MqttBus


def main():
    parser = argparse.ArgumentParser(description="Start a simulator run and follow its status.")
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--scenario", default="mock-w46")
    parser.add_argument("--type", choices=messages.RUN_TYPES, default="twin")
    parser.add_argument("--speed-up", type=int, default=600)
    parser.add_argument("--host", default=os.getenv("MQTT_HOST", "localhost"))
    parser.add_argument("--port", type=int, default=int(os.getenv("MQTT_PORT", "1883")))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")

    request_id = f"r-{uuid.uuid4().hex[:8]}"
    done = threading.Event()

    def on_status(_topic, payload):
        body = json.loads(payload)
        if body.get("run_id") == args.run_id:
            logging.info("status: %s %s", body["state"], body["reason"] or "")
            if body["state"] in ("finished", "rejected", "failed"):
                done.set()

    bus = MqttBus(args.host, args.port)
    bus.subscribe(topics.STATUS, on_status)
    bus.start()
    speed_up = args.speed_up if args.type == "twin" else None
    bus.publish(topics.CONTROL, messages.control_start(request_id, args.run_id, args.scenario,
                                                       args.type, speed_up))
    try:
        while not done.wait(0.5):
            pass
    except KeyboardInterrupt:
        bus.publish(topics.CONTROL, messages.control_stop(f"{request_id}-stop", args.run_id))
        done.wait(5)
    finally:
        bus.stop()


if __name__ == "__main__":
    main()
