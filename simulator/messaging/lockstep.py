"""Lockstep with EcoTwin (contract section 6; UR-SM-06, UR-CN-07).

For every step k the runner calls begin_step(k), publishes the messages of
step k and then wait(min_step_s). Acknowledgements and Commands arrive on the
MQTT thread through on_ack and on_command. wait() blocks until EcoTwin has
acknowledged step k and every announced Command has arrived, or a time-out
passes, and returns the Commands to apply before step k+1 in the order
issued_at, message_id (a later Command for the same Actuator wins).

Without an acknowledgement EcoTwin counts as disconnected: nothing is applied,
so every Actuator keeps its last state, and later steps wait only the step
time for an acknowledgement until one arrives again.
"""

import logging
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass

from messaging import messages, topics
from messaging.messages import MessageError

log = logging.getLogger(__name__)

# Setpoints the simulated air conditioners accept; EcoTwin keeps its own
# commands within 18-26 C (UR-CT-08).
DEVICE_SETPOINT_RANGE_C = (16.0, 30.0)


@dataclass(frozen=True)
class Timeouts:
    """Margins in wall-clock seconds. SDD 5.3: the time-outs are derived from the Speed-up,
    so the window is each margin plus T, the wall-clock length of one step (60 / Speed-up):
    at Speed-up 600 that adds 0.1 s, at Speed-up 1 a full minute, in which a slow EcoTwin
    still answers."""

    ack_s: float = 5.0        # margin after publishing, for the acknowledgement
    commands_s: float = 2.0   # margin after the acknowledgement, for missing Commands

    def ack_window(self, step_s):
        return self.ack_s + step_s

    def commands_window(self, step_s):
        return self.commands_s + step_s


@dataclass(frozen=True)
class StepOutcome:
    step: int
    acknowledged: bool
    commands: tuple = ()   # Commands to apply, in order
    rejected: tuple = ()   # (Command, reason) of this step that are not applied
    missing: int = 0       # announced but not received; then nothing is applied


class Lockstep:
    def __init__(self, run_id, actuator_ids, timeouts=Timeouts(), history=100_000):
        self.run_id = run_id
        self.connected = True
        self._actuators = frozenset(actuator_ids)
        self._timeouts = timeouts
        self._history = history
        self._cond = threading.Condition()
        self._step = None
        self._started = None
        self._ack = None
        self._received = {}           # message_id -> Command of the current step
        self._seen = OrderedDict()    # message ids already handled (QoS 1 duplicates)
        self._applied = OrderedDict()  # command_id -> effect of every applied Command

    @property
    def step_started(self):
        """Wall clock (time.monotonic) at which the current or last step began."""
        return self._started

    def begin_step(self, step):
        """Open step k before its messages are published."""
        with self._cond:
            self._step = step
            self._started = time.monotonic()
            self._ack = None
            self._received = {}

    def on_ack(self, ack):
        """Record an acknowledgement; returns accepted, duplicate or ignored."""
        with self._cond:
            if ack.run_id != self.run_id:
                return "ignored"
            if not self._first_time(ack.message_id):
                return "duplicate"
            if ack.step != self._step or self._ack is not None:
                log.info("ignored acknowledgement of step %s during step %s", ack.step, self._step)
                return "ignored"
            self._ack = ack
            self._cond.notify_all()
            return "accepted"

    def on_command(self, command):
        """Record a Command of the current step; returns accepted, duplicate or ignored."""
        with self._cond:
            if command.run_id != self.run_id:
                return "ignored"
            if not self._first_time(command.message_id):
                return "duplicate"
            if command.step != self._step:
                log.warning("ignored Command %s of step %s during step %s",
                            command.command_id, command.step, self._step)
                return "ignored"
            self._received[command.message_id] = command
            self._cond.notify_all()
            return "accepted"

    def wait(self, min_step_s, sleep=True):
        """Wait for the acknowledgement and Commands of the current step, then
        keep the step at least min_step_s (60 / Speed-up) long; with sleep=False
        the caller keeps the step time (and may end it early)."""
        with self._cond:
            step = self._step
            ack_window = self._timeouts.ack_window(min_step_s) if self.connected else min_step_s
            self._wait_until(lambda: self._ack is not None, ack_window)
            if self._ack is None:
                if self.connected:
                    log.warning("no acknowledgement of step %s: EcoTwin disconnected, "
                                "Actuators keep their last state", step)
                self.connected = False
                outcome = StepOutcome(step, acknowledged=False)
            else:
                if not self.connected:
                    log.info("acknowledgement of step %s: EcoTwin connected again", step)
                self.connected = True
                outcome = self._collect(step, min_step_s)
            self._step = None
            started = self._started
        rest = started + min_step_s - time.monotonic()
        if sleep and rest > 0:
            time.sleep(rest)
        return outcome

    def _collect(self, step, min_step_s=0.0):
        announced = self._ack.commands_sent
        self._wait_until(lambda: len(self._received) >= announced, self._timeouts.commands_window(min_step_s))
        received = list(self._received.values())
        if len(received) < announced:
            log.warning("step %s: %s of %s Commands arrived; none applied",
                        step, len(received), announced)
            return StepOutcome(step, True, missing=announced - len(received))
        if len(received) > announced:
            log.warning("step %s: %s Commands arrived, %s announced", step, len(received), announced)
        apply, rejected = [], []
        for command in sorted(received, key=lambda c: (c.issued_at, c.message_id)):
            reason = self._reject_reason(command)
            if reason:
                log.warning("step %s: Command %s not applied: %s", step, command.command_id, reason)
                rejected.append((command, reason))
                continue
            apply.append(command)
            self._remember(self._applied, command.command_id, command.effect)
        return StepOutcome(step, True, commands=tuple(apply), rejected=tuple(rejected))

    def _reject_reason(self, command):
        if command.actuator_id not in self._actuators:
            return "unknown_actuator"
        low, high = DEVICE_SETPOINT_RANGE_C
        if command.setpoint_c is not None and not low <= command.setpoint_c <= high:
            return "setpoint_out_of_range"
        applied = self._applied.get(command.command_id)
        if applied is not None:
            return "already_applied" if applied == command.effect else "conflicting_command_id"
        return None

    def _wait_until(self, ready, seconds):
        deadline = time.monotonic() + seconds
        while not ready():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return
            self._cond.wait(remaining)

    def _first_time(self, message_id):
        if message_id in self._seen:
            return False
        self._remember(self._seen, message_id, True)
        return True

    def _remember(self, table, key, value):
        table[key] = value
        if len(table) > self._history:
            table.popitem(last=False)


def attach(bus, lockstep):
    """Route the acknowledgements and Commands of the lockstep's run to it."""
    run_id = lockstep.run_id

    def on_ack(_topic, payload):
        try:
            lockstep.on_ack(messages.parse_ack(payload))
        except MessageError as exc:
            log.warning("dropped acknowledgement: %s", exc)

    def on_command(topic, payload):
        try:
            lockstep.on_command(messages.parse_command(payload, topic))
        except MessageError as exc:
            log.warning("dropped Command on %s: %s", topic, exc)

    bus.subscribe(topics.clock_ack(run_id), on_ack)
    bus.subscribe(topics.commands_subscription(run_id), on_command)
