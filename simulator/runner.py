"""The full-floor simulator of SIM_MODE=v1 (docs/contracts/simulator-v1.md, sections 5-8).

Server answers run control (IF-06) and runs one run at a time:

- Twin Run, in lockstep with EcoTwin. Every step the physics runs with the
  current device states, its true values go to the Evaluation Log, and the
  sensor readings, device reports, window and card events and the clock are
  published. The simulator then waits for EcoTwin; the Commands it receives
  take effect from the next step. Without an acknowledgement the devices keep
  their state (UR-CN-07). At the start every device is in Standby.
- Baseline Run, without EcoTwin. The Manual Behaviour Model operates the
  devices, only the run status is published and the run goes as fast as it can.

A Twin Run can be paused between two steps and fast-forwarded: the minutes up
to a given step are computed at once, with the Manual Behaviour Model running
the devices and nothing published, so EcoTwin does not see them (contract
section 6). The Evaluation Log still has every minute.
"""

import logging
import queue
import threading
import time
from dataclasses import replace
from pathlib import Path

from generators.evaluation_log import EvaluationLog, log_path
from generators.sensors import RoomMeters, RoomSensors
from models.faults import faults_of_room
from messaging import messages, topics
from messaging.lockstep import Lockstep, Timeouts, attach
from messaging.messages import ActuatorReport, CardRead, MessageIds, RoomFrame, StepFrame
from messaging.run_control import RunControl
from models import floor
from models.baseline import SETPOINT_C, manual_device_states
from models.hvac import DeviceStates
from scenarios import defaults as d
from scenarios.loader import ScenarioError, find_scenario, load_scenario

log = logging.getLogger(__name__)

STANDBY = DeviceStates(ac_on=False, ac_setpoint_c=SETPOINT_C, vent_on=False, purifier_on=False)


def actuator_ids(room_id):
    kinds = ("ac", "vent", "purifier") if d.room_parameters(room_id).has_ventilation else ("ac", "purifier")
    return [f"{room_id}.{kind}" for kind in kinds]


def true_values(state):
    """Quantities of a floor.RoomState as the sensors measure them."""
    return {"temperature_c": state.air_c, "relative_humidity_pct": state.relative_humidity_pct(),
            "co2_ppm": state.co2_ppm, "pm25_ugm3": state.pm25_ugm3}


def sensor_context(result):
    """What the sensor noise of a Room depends on, from a floor.StepResult."""
    return {"occupied": result.headcount > 0, "window_open": result.window_open,
            "ac_on": result.devices.ac_on,
            "ventilation_on": result.devices.vent_on and result.energy_wh["vent"] is not None}


def apply_command(devices, command):
    """Device states of the Room after one Command."""
    kind = command.actuator_id.rsplit(".", 1)[1]
    on = command.operating_state == "on"
    if kind == "ac":
        setpoint = devices.ac_setpoint_c if command.setpoint_c is None else command.setpoint_c
        return replace(devices, ac_on=on, ac_setpoint_c=setpoint)
    if kind == "vent":
        return replace(devices, vent_on=on)
    return replace(devices, purifier_on=on)


class StepEvents:
    """Window changes and card reads of every step, at their second (contract IF-03).

    The physics counts an event for its whole step; the messages carry its second.
    """

    def __init__(self, scenario):
        self._windows, self._cards = {}, {}
        for event in scenario.occupancy:
            offset = max(0, int((event.time - scenario.start).total_seconds()))
            step, second = divmod(offset, d.STEP_SECONDS)
            if event.event in ("window_open", "window_close"):
                self._windows.setdefault(step, {}).setdefault(event.room_id, {})[second] = \
                    event.event == "window_open"
            elif event.event == "card_read":
                self._cards.setdefault(step, []).append(CardRead(second, event.role, event.pseudonym))
        self._open = dict.fromkeys(scenario.room_ids, False)

    def cards(self, step):
        return tuple(self._cards.get(step, ()))

    def window(self, step, room_id):
        """(state at second 0, changes as (second, state)) of a Room; call once per Room and step."""
        events = dict(self._windows.get(step, {}).get(room_id, {}))
        state = events.pop(0, self._open[room_id])
        at_start, changes = state, []
        for second in sorted(events):
            if events[second] != state:
                state = events[second]
                changes.append((second, _window(state)))
        self._open[room_id] = state
        return _window(at_start), tuple(changes)


def _window(is_open):
    return "open" if is_open else "closed"


def _state(on):
    return "on" if on else "standby"


class Pacing:
    """Pause and fast-forward of a Twin Run; set by run control, read by the run loop."""

    def __init__(self):
        self._cond = threading.Condition()
        self._paused = False
        self._until_step = -1

    @property
    def paused(self):
        with self._cond:
            return self._paused

    def pause(self):
        with self._cond:
            self._paused = True
            self._cond.notify_all()

    def resume(self):
        with self._cond:
            self._paused = False
            self._cond.notify_all()

    def fast_forward(self, until_step):
        with self._cond:
            self._until_step = until_step
            self._cond.notify_all()

    def wake(self):
        """Let a waiting or paused run see that it was stopped."""
        with self._cond:
            self._cond.notify_all()

    def skipping(self, step):
        """Step k is skipped by a fast-forward."""
        with self._cond:
            return step < self._until_step

    def wait_step(self, started, min_step_s, stop=None):
        """The rest of the step's minimum wall time (60 / Speed-up); a fast-forward,
        a pause or a stop ends it at once, so even at 1x they act without delay."""
        deadline = started + min_step_s
        with self._cond:
            until = self._until_step
            while self._until_step == until and not self._paused and not (stop is not None and stop.is_set()):
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return
                self._cond.wait(min(remaining, 0.2))

    def hold(self, stop=None):
        """Between two steps: wait while the run is paused (or until it is stopped)."""
        with self._cond:
            while self._paused and not (stop is not None and stop.is_set()):
                self._cond.wait(0.2)


def _reports(room_id, devices, energy, last_command):
    reports = [ActuatorReport(f"{room_id}.ac", _state(devices.ac_on), devices.ac_setpoint_c,
                              energy["ac"], last_command.get(f"{room_id}.ac"))]
    if energy["vent"] is not None:
        reports.append(ActuatorReport(f"{room_id}.vent", _state(devices.vent_on), None,
                                      energy["vent"], last_command.get(f"{room_id}.vent")))
    reports.append(ActuatorReport(f"{room_id}.purifier", _state(devices.purifier_on), None,
                                  energy["purifier"], last_command.get(f"{room_id}.purifier")))
    return tuple(reports)


def twin_run(scenario, run_id, bus, speed_up, path, timeouts=Timeouts(), stop=None, steps=None, pacing=None):
    """Run a Twin Run in lockstep with EcoTwin; returns 'finished' or 'stopped'."""
    pacing = pacing or Pacing()
    rooms = scenario.room_ids
    devices = {room: STANDBY for room in rooms}
    last_command = {}
    lockstep = Lockstep(run_id, [a for room in rooms for a in actuator_ids(room)], timeouts)
    attach(bus, lockstep)
    sensors = {room: RoomSensors(room, scenario.seed, faults=faults_of_room(scenario.faults, room))
               for room in rooms}
    meters = {room: RoomMeters(room, scenario.seed) for room in rooms}
    events = StepEvents(scenario)
    ids = MessageIds()
    min_step_s = d.STEP_SECONDS / speed_up
    skipping = False

    def device_states(room, params, step_start):
        # While fast-forwarding the Manual Behaviour Model runs the devices, as in a Baseline Run.
        return manual_device_states(step_start, params.has_ventilation) if skipping else devices[room]

    physics = floor.run_steps(scenario, device_states, steps)

    with EvaluationLog(path, run_id, scenario, run_type="twin") as evaluation:
        step = 0
        while True:
            skipping = pacing.skipping(step)
            if not skipping:
                lockstep.begin_step(step)
            try:
                step, simulated_at, results = next(physics)
            except StopIteration:
                return "finished"
            if skipping:
                # Nothing is published and EcoTwin is not waited for: it never sees these minutes.
                # The devices stay as the schedule leaves them; window state follows the Scenario.
                for room, result in results.items():
                    evaluation.write(step, simulated_at, room, result)
                    events.window(step, room)
                    devices[room] = result.devices
                if stop is not None and stop.is_set():
                    return "stopped"
                step += 1
                continue
            frames = []
            for room, result in results.items():
                evaluation.write(step, simulated_at, room, result)
                at_start, changes = events.window(step, room)
                frames.append(RoomFrame(
                    room_id=room,
                    samples=sensors[room].read(true_values(result.state), sensor_context(result), at=simulated_at),
                    reports=_reports(room, result.devices, meters[room].read(result.energy_wh), last_command),
                    window_at_start=at_start,
                    window_changes=changes,
                ))
            frame = StepFrame(step, tuple(frames), events.cards(step))
            for topic, body in messages.build_step(run_id, ids, scenario.start, frame, speed_up):
                bus.publish(topic, body)
            outcome = lockstep.wait(min_step_s, sleep=False)
            for command in outcome.commands:
                room = command.actuator_id.rsplit(".", 1)[0]
                devices[room] = apply_command(devices[room], command)
                last_command[command.actuator_id] = command.command_id
            pacing.wait_step(lockstep.step_started, min_step_s, stop)
            pacing.hold(stop)        # a pause takes effect here, after the step's Commands
            if stop is not None and stop.is_set():
                return "stopped"
            step += 1


def baseline_run(scenario, run_id, path, stop=None, steps=None):
    """Run a Baseline Run (Manual Behaviour Model, nothing published); returns 'finished' or 'stopped'."""
    def device_states(_room, params, step_start):
        return manual_device_states(step_start, params.has_ventilation)

    with EvaluationLog(path, run_id, scenario, run_type="baseline") as evaluation:
        for step, simulated_at, results in floor.run_steps(scenario, device_states, steps):
            for room, result in results.items():
                evaluation.write(step, simulated_at, room, result)
            if stop is not None and stop.is_set():
                return "stopped"
    return "finished"


class Server:
    """Answers run control on the bus and runs one run at a time (UR-SM-08)."""

    def __init__(self, bus, data_dir, timeouts=Timeouts(), steps=None):
        self.bus = bus
        self.data_dir = Path(data_dir)
        self.timeouts = timeouts
        self.steps = steps            # tests: run only the first steps of a Scenario
        self.shutdown = threading.Event()
        self._lock = threading.Lock()
        self._control = RunControl(self._scenario_exists)
        self._starts = queue.Queue()
        self._stop_run = threading.Event()
        self._pacing = Pacing()      # of the active run
        bus.subscribe(topics.CONTROL, self._on_control)

    def stop(self):
        """End the active run and serve_forever()."""
        self._stop_run.set()
        self._pacing.wake()
        self.shutdown.set()

    def serve_forever(self):
        while not self.shutdown.is_set():
            try:
                request, pacing = self._starts.get(timeout=0.2)
            except queue.Empty:
                continue
            self._run(request, pacing)

    def _scenario_exists(self, scenario_id):
        try:
            find_scenario(scenario_id, self.data_dir)
            return True
        except ScenarioError:
            return False

    def _on_control(self, _topic, payload):
        with self._lock:
            decision = self._control.handle(payload)
            if decision.start is not None:
                self._stop_run.clear()
                self._pacing = Pacing()
                self._starts.put((decision.start, self._pacing))
            if decision.stop:
                self._stop_run.set()
                self._pacing.wake()
            if decision.pause:
                self._pacing.pause()
            if decision.resume:
                self._pacing.resume()
            if decision.fast_forward is not None:
                self._pacing.fast_forward(decision.fast_forward)
            for body in decision.statuses:
                self.bus.publish(topics.STATUS, body)

    def _run(self, request, pacing=None):
        log.info("%s run %s of scenario %s started", request.run_type, request.run_id, request.scenario_id)
        try:
            scenario = load_scenario(request.scenario_id, self.data_dir)
        except ScenarioError as exc:
            log.error("run %s: %s", request.run_id, exc)
            self._end(request, lambda control: control.fail("scenario_error"))
            return
        path = log_path(self.data_dir, request.run_id)
        try:
            if request.run_type == "twin":
                outcome = twin_run(scenario, request.run_id, self.bus, request.speed_up, path,
                                   self.timeouts, self._stop_run, self.steps, pacing)
            else:
                outcome = baseline_run(scenario, request.run_id, path, self._stop_run, self.steps)
        except Exception:
            log.exception("run %s failed", request.run_id)
            self._end(request, lambda control: control.fail("internal_error"))
            return
        log.info("run %s %s; Evaluation Log %s", request.run_id, outcome, path)
        if outcome == "finished":
            self._end(request, lambda control: control.finish())
        # A stopped run got its status when the stop request was answered.

    def _end(self, request, status_of):
        with self._lock:
            active = self._control.active
            if active is None or active.request_id != request.request_id:
                return
            self.bus.publish(topics.STATUS, status_of(self._control))
