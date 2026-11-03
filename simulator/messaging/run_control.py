"""Run start and stop requests and run status (IF-06; contract section 5, UR-SM-08).

RunControl only decides: it answers each request with the status messages to
publish on ecotwin/v1/status and tells the runner whether to start or stop a
run. One run at a time. A repeated request_id with the same content gets its
earlier status again and starts nothing; with other content it is rejected.
"""

import logging
from dataclasses import dataclass

from messaging import messages
from messaging.messages import MessageError, MessageIds

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Decision:
    statuses: tuple       # status bodies to publish, in order
    start: object = None  # ControlRequest of a run to start
    stop: bool = False    # stop the active run


class RunControl:
    def __init__(self, scenario_exists):
        self._scenario_exists = scenario_exists
        self._ids = MessageIds("s")
        self._requests = {}   # request_id -> [ControlRequest, last status body]
        self.active = None    # start request of the running run

    def handle(self, payload):
        """Answer one request from ecotwin/v1/control."""
        try:
            request = messages.parse_control(payload)
        except MessageError as exc:
            if exc.request_id is None:
                log.warning("dropped run-control message: %s", exc)
                return Decision(())
            log.warning("rejected run-control request %s: %s", exc.request_id, exc)
            return Decision((self._status(exc.run_id, exc.request_id, "rejected", "invalid_request"),))

        known = self._requests.get(request.request_id)
        if known is not None:
            if known[0] == request:
                return Decision((known[1],))
            return Decision((self._status(request.run_id, request.request_id, "rejected",
                                          "duplicate_request"),))

        if request.action == "start":
            if self.active is not None:
                return self._answer(request, "rejected", "run_active")
            if not self._scenario_exists(request.scenario_id):
                return self._answer(request, "rejected", "unknown_scenario")
            self.active = request
            return self._answer(request, "running", start=request)

        if self.active is None or self.active.run_id != request.run_id:
            return self._answer(request, "rejected", "unknown_run")
        decision = self._answer(request, "finished", "stopped", stop=True)
        # A repeated start request of this run now gets the run's final status.
        start = self.active
        self._requests[start.request_id][1] = self._status(start.run_id, start.request_id,
                                                           "finished", "stopped")
        self.active = None
        return decision

    def finish(self):
        """Status of the active run after its Scenario ended."""
        return self._end("finished", None)

    def fail(self, reason):
        """Status of the active run after it could not start or broke off
        (scenario_error, internal_error)."""
        return self._end("failed", reason)

    def _end(self, state, reason):
        if self.active is None:
            raise RuntimeError("no active run")
        start = self.active
        body = self._status(start.run_id, start.request_id, state, reason)
        self._requests[start.request_id][1] = body
        self.active = None
        return body

    def _answer(self, request, state, reason=None, start=None, stop=False):
        body = self._status(request.run_id, request.request_id, state, reason)
        self._requests[request.request_id] = [request, body]
        return Decision((body,), start=start, stop=stop)

    def _status(self, run_id, request_id, state, reason):
        return messages.status(run_id, self._ids.next(), request_id, state, reason)
