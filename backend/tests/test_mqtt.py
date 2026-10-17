from paho.mqtt.packettypes import PacketTypes
from paho.mqtt.reasoncodes import ReasonCode

from app import mqtt as checks


def test_readiness_accepts_real_paho_reason_code(monkeypatch):
    class FakeClient:
        def __init__(self, *args, **kwargs):
            self.on_connect = None
            self.stopped = False

        def connect(self, *args, **kwargs):
            pass

        def loop_start(self):
            self.on_connect(self, None, None, ReasonCode(PacketTypes.CONNACK, identifier=0))

        def disconnect(self):
            pass

        def loop_stop(self):
            self.stopped = True

    instance = FakeClient()
    monkeypatch.setattr(checks.mqtt, "Client", lambda *args, **kwargs: instance)
    assert checks.check_mqtt() is True
    assert instance.stopped
