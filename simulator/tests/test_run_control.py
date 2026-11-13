import json
import unittest

from messaging import messages
from messaging.run_control import RunControl


def start(request_id="r-1", run_id="twin-1", scenario_id="mock-w46", run_type="twin", speed_up=600):
    return json.dumps(messages.control_start(request_id, run_id, scenario_id, run_type, speed_up))


def stop(request_id="r-2", run_id="twin-1"):
    return json.dumps(messages.control_stop(request_id, run_id))


def pause(request_id="r-p", run_id="twin-1"):
    return json.dumps(messages.control_pause(request_id, run_id))


def resume(request_id="r-r", run_id="twin-1"):
    return json.dumps(messages.control_resume(request_id, run_id))


def fast_forward(request_id="r-f", run_id="twin-1", until_step=600):
    return json.dumps(messages.control_fast_forward(request_id, run_id, until_step))


class RunControlTests(unittest.TestCase):
    def setUp(self):
        self.control = RunControl(scenario_exists=lambda scenario_id: scenario_id == "mock-w46")

    def only_status(self, decision):
        self.assertEqual(len(decision.statuses), 1)
        status = decision.statuses[0]
        return status["state"], status["reason"], status["request_id"]

    def test_start_then_finish(self):
        decision = self.control.handle(start())
        self.assertEqual(self.only_status(decision), ("running", None, "r-1"))
        self.assertEqual(decision.start.run_id, "twin-1")
        finished = self.control.finish()
        self.assertEqual((finished["state"], finished["reason"], finished["request_id"]), ("finished", None, "r-1"))
        self.assertIsNone(self.control.active)

    def test_one_run_at_a_time(self):
        self.control.handle(start())
        decision = self.control.handle(start("r-5", "twin-2"))
        self.assertEqual(self.only_status(decision), ("rejected", "run_active", "r-5"))
        self.assertIsNone(decision.start)

    def test_repeated_request_gets_the_same_status_and_starts_nothing(self):
        first = self.control.handle(start())
        again = self.control.handle(start())
        self.assertEqual(again.statuses, first.statuses)
        self.assertIsNone(again.start)

    def test_same_request_id_with_other_content_is_rejected(self):
        self.control.handle(start())
        decision = self.control.handle(start(speed_up=60))
        self.assertEqual(self.only_status(decision), ("rejected", "duplicate_request", "r-1"))

    def test_unknown_scenario_and_unknown_run(self):
        self.assertEqual(self.only_status(self.control.handle(start(scenario_id="w99"))),
                         ("rejected", "unknown_scenario", "r-1"))
        self.assertEqual(self.only_status(self.control.handle(stop())), ("rejected", "unknown_run", "r-2"))

    def test_stop(self):
        self.control.handle(start())
        decision = self.control.handle(stop())
        self.assertEqual(self.only_status(decision), ("finished", "stopped", "r-2"))
        self.assertTrue(decision.stop)
        self.assertIsNone(self.control.active)
        # The start request of the stopped run now reports how the run ended.
        self.assertEqual(self.only_status(self.control.handle(start())), ("finished", "stopped", "r-1"))

    def test_failure(self):
        self.control.handle(start())
        failed = self.control.fail("scenario_error")
        self.assertEqual((failed["state"], failed["reason"]), ("failed", "scenario_error"))
        with self.assertRaises(RuntimeError):
            self.control.finish()

    def test_invalid_and_malformed_requests(self):
        decision = self.control.handle(start(speed_up=0))
        self.assertEqual(self.only_status(decision), ("rejected", "invalid_request", "r-1"))
        self.assertEqual(self.control.handle(b"{not json").statuses, ())
        self.assertEqual(self.control.handle(json.dumps({"schema_version": 1, "action": "start"})).statuses, ())

    def test_pause_resume_and_fast_forward_of_a_twin_run(self):
        self.control.handle(start())
        paused = self.control.handle(pause())
        self.assertEqual(self.only_status(paused), ("paused", None, "r-p"))
        self.assertTrue(paused.pause)
        resumed = self.control.handle(resume())
        self.assertEqual(self.only_status(resumed), ("running", "resumed", "r-r"))
        self.assertTrue(resumed.resume)
        forward = self.control.handle(fast_forward())
        self.assertEqual(self.only_status(forward), ("running", "fast_forward", "r-f"))
        self.assertEqual(forward.fast_forward, 600)
        self.assertIsNotNone(self.control.active)           # none of them ends the run

    def test_pause_needs_the_running_twin_run(self):
        self.assertEqual(self.only_status(self.control.handle(pause())), ("rejected", "unknown_run", "r-p"))
        self.control.handle(start(run_type="baseline", speed_up=None))
        self.assertEqual(self.only_status(self.control.handle(pause("r-p2"))), ("rejected", "invalid_request", "r-p2"))
        self.assertEqual(self.only_status(self.control.handle(fast_forward("r-f2"))),
                         ("rejected", "invalid_request", "r-f2"))

    def test_fast_forward_needs_a_target_step(self):
        self.control.handle(start())
        body = messages.control_fast_forward("r-f3", "twin-1", 0)
        self.assertEqual(self.only_status(self.control.handle(json.dumps(body))), ("rejected", "invalid_request", "r-f3"))
        del body["until_step"]
        body["request_id"] = "r-f4"
        self.assertEqual(self.only_status(self.control.handle(json.dumps(body))), ("rejected", "invalid_request", "r-f4"))

    def test_status_message_ids_are_sequential(self):
        ids = [self.control.handle(start(f"r-{n}", "x", "w99")).statuses[0]["message_id"] for n in range(3)]
        self.assertEqual(ids, ["s-0000001", "s-0000002", "s-0000003"])


if __name__ == "__main__":
    unittest.main()
