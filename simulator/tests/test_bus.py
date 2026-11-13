import json
import os
import threading
import unittest
import uuid

from messaging.bus import InMemoryBus, MqttBus, encode


class InMemoryBusTests(unittest.TestCase):
    def test_wildcards_and_compact_json(self):
        bus, got = InMemoryBus(), []
        bus.subscribe("ecotwin/v1/run-1/commands/+/+", lambda t, p: got.append(("cmd", t)))
        bus.subscribe("ecotwin/v1/run-1/#", lambda t, p: got.append(("all", t)))
        bus.publish("ecotwin/v1/run-1/commands/office-1/office-1.ac", {"a": 1})
        bus.publish("ecotwin/v1/run-2/clock", {"a": 2})
        self.assertEqual(got, [("cmd", "ecotwin/v1/run-1/commands/office-1/office-1.ac"),
                               ("all", "ecotwin/v1/run-1/commands/office-1/office-1.ac")])
        self.assertEqual(encode({"x": "ü", "y": [1, 2]}), '{"x":"ü","y":[1,2]}'.encode("utf-8"))

    def test_duplicate_delivery(self):
        bus, got = InMemoryBus(duplicate_every=2), []
        bus.subscribe("#", lambda t, p: got.append(json.loads(p)["n"]))
        for n in range(4):
            bus.publish("t", {"n": n})
        self.assertEqual(got, [0, 1, 1, 2, 3, 3])


@unittest.skipUnless(os.getenv("MQTT_TEST_HOST"), "set MQTT_TEST_HOST to test against a real broker")
class MqttBusTests(unittest.TestCase):
    def test_round_trip_through_the_broker(self):
        host, port = os.environ["MQTT_TEST_HOST"], int(os.getenv("MQTT_TEST_PORT", "1883"))
        topic = f"ecotwin/v1/test-{uuid.uuid4().hex[:8]}/clock"
        received, done = [], threading.Event()
        bus = MqttBus(host, port)
        bus.subscribe(topic, lambda t, p: (received.append(json.loads(p)), done.set()))
        bus.start()
        try:
            bus.publish(topic, {"step": 1})
            self.assertTrue(done.wait(5))
            self.assertEqual(received[0], {"step": 1})
        finally:
            bus.stop()


if __name__ == "__main__":
    unittest.main()
