"""Fake EcoTwin for tests and manual end-to-end checks.

It listens to one run on a bus (MqttBus or InMemoryBus). For every clock
message it asks policy(step, clock) for Commands, publishes them and then the
acknowledgement with their number, as the StepSynchronizer does (SDD 3.4).
Steps in drop_acks get no acknowledgement, as if EcoTwin were unreachable.
It also counts the distinct data messages of each step, so a test can compare
them with the clock's data_messages.

    python -m tools.fake_twin --run-id twin-test     # acknowledges every step of that run
"""

import argparse
import json
import logging
import os
import threading
from collections import Counter
from dataclasses import dataclass

from messaging import messages, topics
from messaging.messages import MessageIds

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class CommandSpec:
    actuator_id: str
    operating_state: str
    setpoint_c: object = None
    source: str = "twin"
    command_id: object = None   # default cmd-<step>-<n>


class FakeTwin:
    def __init__(self, bus, run_id, policy=None, drop_acks=()):
        self.bus = bus
        self.run_id = run_id
        self.policy = policy or (lambda step, clock: [])
        self.drop_acks = set(drop_acks)
        self.clocks = []                 # clock bodies, in arrival order
        self.data_messages = Counter()   # step -> distinct data messages received
        self._ids = MessageIds("t")
        self._seen = set()
        self._lock = threading.Lock()
        bus.subscribe(f"{topics.PREFIX}/{run_id}/#", self._on_message)

    def _on_message(self, topic, payload):
        if "/commands/" in topic or topic == topics.clock_ack(self.run_id):
            return  # our own messages
        body = json.loads(payload)
        with self._lock:
            if body["message_id"] in self._seen:
                return
            self._seen.add(body["message_id"])
            if topic != topics.clock(self.run_id):
                self.data_messages[body["step"]] += 1
                return
            self.clocks.append(body)
        self._answer(body)

    def _answer(self, clock):
        step = clock["step"]
        if step in self.drop_acks:
            return
        specs = list(self.policy(step, clock))
        issued_at = messages.parse_time(clock["simulated_at"], "simulated_at")
        for n, spec in enumerate(specs):
            room_id = spec.actuator_id.rsplit(".", 1)[0]
            self.bus.publish(
                topics.command(self.run_id, room_id, spec.actuator_id),
                messages.command(self.run_id, self._ids.next(),
                                 spec.command_id or f"cmd-{step:05d}-{n}", step, spec.actuator_id,
                                 spec.operating_state, spec.setpoint_c, spec.source, issued_at),
            )
        self.bus.publish(topics.clock_ack(self.run_id),
                         messages.ack(self.run_id, self._ids.next(), step, len(specs)))


def main():
    from messaging.bus import MqttBus

    parser = argparse.ArgumentParser(description="Acknowledge every step of a simulator run.")
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--host", default=os.getenv("MQTT_HOST", "localhost"))
    parser.add_argument("--port", type=int, default=int(os.getenv("MQTT_PORT", "1883")))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    bus = MqttBus(args.host, args.port)
    twin = FakeTwin(bus, args.run_id)
    bus.start()
    log.info("acknowledging run %s on %s:%s; Ctrl+C stops", args.run_id, args.host, args.port)
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        pass
    finally:
        bus.stop()
        log.info("acknowledged %s steps", len(twin.clocks))


if __name__ == "__main__":
    main()
