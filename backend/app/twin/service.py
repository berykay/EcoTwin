"""TwinService: the StepSynchronizer of SDD 3.4 and the run lifecycle (IF-04, IF-06).

MQTT handlers only put messages on a bounded queue; one worker thread handles
them in order, so the state below has a single owner. For every step k:

1. data messages are validated and buffered; the clock gives their number;
2. when the clock and that many distinct messages are in, the step is written
   in one transaction (DataAcquisition), Commands echoed by IF-02 are confirmed;
3. the OccupancyEstimator is started on the committed step (OccupancyRunner);
   control uses the newest finished estimate;
4. the ControlManager decides and the CommandDispatcher closes the Command
   set of step k (new Commands plus unconfirmed ones sent again);
5. the acknowledgement carries the number of Commands sent.

If the data of a step is incomplete when the data time-out ends, or no clock
arrives within the step time plus a margin, EcoTwin is Degraded: it writes what
it has, sends no Commands and acknowledges every further step with 0 until a
step is complete again (SDD 3.4, UR-CN-07).
"""

from __future__ import annotations

import logging
import os
import queue
import threading
import time
import uuid
from collections import deque
from dataclasses import dataclass, field, replace
from datetime import timedelta
from pathlib import Path
from typing import Any

from app.auth import user_row
from app.twin import alerts as alert_rules
from app.twin import messages
from app.twin.alerts import AlertManager
from app.twin.control import (FRESH_FOR, SETPOINT_RANGE_C, STEP, CommandDispatcher, ControlInputs,
                              ControlManager, Override)
from app.twin.floor_state import EstimateResult, StepUpdate
from app.twin.ingest import DataAcquisition, StepBuffer
from app.twin.messages import MessageError
from app.twin.reporting import ReportingEvaluation
from app.twin.store import TwinStore

log = logging.getLogger(__name__)

QUEUE_SIZE = 20_000     # about 150 steps of a 9-room floor
# An occupancy estimate older than this is not used for control. The estimator now gets the
# step's floor state from memory (StepUpdate) and forecasts only every few steps, so an
# estimate normally finishes within the step time at Speed-up 600 and control uses the one of
# step k-1 (UR-OC-01: Data Age <= 60 s). The limit covers a slow machine: with a limit of 10
# control once fell back to the CO2 rule for one step, took a just-occupied office for empty
# and the 10 min rule then kept its AC off (control-interpretations.md, item 6).
MAX_ESTIMATE_AGE_STEPS = 30
# Start an estimate only every N steps. 1 = every step; a larger N frees CPU for the lockstep at
# Speed-up 600 (UR-PF-05) at the cost of older estimates (UR-OC-01).
OCCUPANCY_EVERY_STEPS = max(1, int(os.getenv("OCCUPANCY_EVERY_STEPS", "1")))


def _holds(override: dict[str, Any], reported) -> bool:
    """The Actuator already is as the override wants, so no Command was needed."""
    return ((override["state"] is None or override["state"] == reported.operating_state)
            and (override["setpoint_c"] is None or override["setpoint_c"] == reported.setpoint_c))


def _median(values) -> float | None:
    ordered = sorted(values)
    return round(ordered[len(ordered) // 2], 1) if ordered else None


class RunConflict(RuntimeError):
    """A run is already active (IF-06 allows one at a time)."""


class OverrideRejected(Exception):
    """An override request the API answers with an HTTP error."""

    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


@dataclass
class Timeouts:
    """Margins in wall-clock seconds. SDD 5.3: the three time-outs are derived from the Speed-up.
    With T the wall-clock length of one step (60 / Speed-up), EcoTwin waits T + clock_margin_s
    for the next clock and, after the clock, T + data_s for the missing data messages. The
    Simulator's acknowledgement window is T + 5 s, so data_s must stay below 5 s."""

    data_s: float = 1.0          # margin after the clock, for missing data messages
    clock_margin_s: float = 3.0  # margin added to T while waiting for a clock

    def data_window(self, step_s: float) -> float:
        return self.data_s + step_s

    def clock_window(self, step_s: float) -> float:
        return self.clock_margin_s + step_s


@dataclass
class ActiveRun:
    run_id: str
    scenario_id: str
    speed_up: int = 600
    last_done: int = -1
    buffers: dict[int, StepBuffer] = field(default_factory=dict)
    last_ack_wall: float = field(default_factory=time.monotonic)
    occupancy: dict[str, str] = field(default_factory=dict)
    estimate: EstimateResult | None = None     # the newest finished estimate (flags for Alerts and views)
    inputs: ControlInputs = field(default_factory=ControlInputs)
    settings_version: int = 0                  # bumped on every reload of the inputs
    last_submitted: int | None = None          # step last handed to the estimator
    last_clock_at: Any = None     # Simulated Time of the newest closed step
    first_at: Any = None          # start of the first step this backend saw (silent Sensor check)


class OccupancyRunner:
    """Runs the OccupancyEstimator beside the lockstep, on the newest committed step.

    One estimate takes longer than a step lasts at Speed-up 600 (about 0.1 s), so
    waiting for it before the acknowledgement would slow every run. The control
    of step k therefore uses the newest finished estimate, normally that of
    step k-1; steps that arrive while an estimate runs are skipped.
    """

    def __init__(self, estimator):
        self.estimator = estimator
        self._cond = threading.Condition()
        self._pending: tuple[str, str, int, StepUpdate | None] | None = None
        self._latest: dict[str, tuple[int, dict[str, str]]] = {}
        self._results: dict[str, EstimateResult] = {}
        self._stop = False
        self.skipped = 0
        self._thread = threading.Thread(target=self._run, name="twin-occupancy", daemon=True)
        self._thread.start()

    def submit(self, run_id: str, scenario_id: str, step: int, update: StepUpdate | None = None) -> None:
        with self._cond:
            if self._pending is not None:
                self.skipped += 1
            self._pending = (run_id, scenario_id, step, update)
            self._cond.notify()

    def latest(self, run_id: str) -> tuple[int | None, dict[str, str]]:
        with self._cond:
            return self._latest.get(run_id, (None, {}))

    def latest_result(self, run_id: str) -> EstimateResult | None:
        with self._cond:
            return self._results.get(run_id)

    def stop(self) -> None:
        with self._cond:
            self._stop = True
            self._cond.notify()

    def _run(self) -> None:
        while True:
            with self._cond:
                while self._pending is None and not self._stop:
                    self._cond.wait()
                if self._stop:
                    return
                run_id, scenario_id, step, update = self._pending
                self._pending = None
            try:
                rows = _estimate(self.estimator, run_id, scenario_id, step, update)
            except Exception:
                log.exception("twin: occupancy estimate of step %s failed", step)
                continue
            if rows:
                with self._cond:
                    self._latest = {run_id: (step, {r["room_id"]: r["occupancy_state"] for r in rows})}
                    self._results = {run_id: _result(step, rows)}


def _estimate(estimator, run_id: str, scenario_id: str, step: int, update: StepUpdate | None) -> list[dict]:
    """The estimator's rows for a step: from the floor state in memory when the estimator takes
    it (SDD Table 8), else from the tables."""
    if update is not None and hasattr(estimator, "estimate_update"):
        return estimator.estimate_update(update)
    return estimator.estimate_step(run_id, scenario_id, step)


def _result(step: int, rows: list[dict]) -> EstimateResult:
    out = EstimateResult(step)
    for r in rows:
        out.states[r["room_id"]] = r["occupancy_state"]
        if r.get("headcount") is not None:
            out.headcounts[r["room_id"]] = int(r["headcount"])
        if r.get("co2_headcount") is not None:
            out.co2_headcounts[r["room_id"]] = int(r["co2_headcount"])
        if r.get("low_confidence"):
            out.low_confidence.add(r["room_id"])
        if r.get("capacity_exceeded"):
            out.capacity_exceeded.add(r["room_id"])
    return out


_process_estimator = None


def _process_init() -> None:
    """Runs once in the estimator process: its own model and database connections."""
    global _process_estimator
    import os
    # XGBoost and BLAS would otherwise take every core and starve the lockstep worker.
    for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ.setdefault(var, os.getenv("OCCUPANCY_THREADS", "1"))
    # Lower priority: the lockstep gets the CPU first, the estimate uses what is left (UR-PF-05).
    if hasattr(os, "nice"):
        try:
            os.nice(int(os.getenv("OCCUPANCY_NICE", "10")))
        except OSError:
            pass
    from app.services.occupancy import OccupancyEstimator, OccupancyRepository
    _process_estimator = OccupancyEstimator(OccupancyRepository())


def _process_estimate(run_id: str, scenario_id: str, step: int, update: StepUpdate | None = None) -> EstimateResult:
    rows = _estimate(_process_estimator, run_id, scenario_id, step, update)
    return _result(step, rows)


class ProcessOccupancyRunner:
    """OccupancyRunner in a separate process: pandas and XGBoost then do not hold the
    worker's GIL, so the lockstep keeps its pace while an estimate runs."""

    def __init__(self):
        import multiprocessing
        from concurrent.futures import ProcessPoolExecutor
        # spawn, not fork: the parent already runs MQTT and database threads.
        self._pool = ProcessPoolExecutor(max_workers=1, initializer=_process_init,
                                         mp_context=multiprocessing.get_context("spawn"))
        self._lock = threading.Lock()
        self._running = None
        self._pending: tuple[str, str, int, StepUpdate | None] | None = None
        self._latest: dict[str, tuple[int, dict[str, str]]] = {}
        self._results: dict[str, EstimateResult] = {}
        self.skipped = 0
        self._stopped = False

    def submit(self, run_id: str, scenario_id: str, step: int, update: StepUpdate | None = None) -> None:
        with self._lock:
            if self._stopped:
                return
            if self._running is not None:
                if self._pending is not None:
                    self.skipped += 1
                    dropped = self._pending[3]
                    if update is not None and dropped is not None:
                        # The estimator never sees the dropped step: its Card Read Events go with
                        # this one (its readings are one minute of a 45 min history; the feature
                        # grid carries the last value over that minute).
                        update = replace(update, card_reads=dropped.card_reads + update.card_reads)
                self._pending = (run_id, scenario_id, step, update)
                return
            self._start(run_id, scenario_id, step, update)

    def _start(self, run_id: str, scenario_id: str, step: int, update: StepUpdate | None) -> None:
        future = self._pool.submit(_process_estimate, run_id, scenario_id, step, update)
        self._running = future
        future.add_done_callback(lambda f: self._done(f, run_id, step))

    def _done(self, future, run_id: str, step: int) -> None:
        try:
            result = future.result()
        except Exception:
            log.exception("twin: occupancy estimate of step %s failed", step)
            result = None
        with self._lock:
            if result is not None and result.states:
                self._latest = {run_id: (step, result.states)}
                self._results = {run_id: result}
            self._running = None
            if self._pending is not None and not self._stopped:
                pending, self._pending = self._pending, None
                self._start(*pending)

    def latest(self, run_id: str) -> tuple[int | None, dict[str, str]]:
        with self._lock:
            return self._latest.get(run_id, (None, {}))

    def latest_result(self, run_id: str) -> EstimateResult | None:
        with self._lock:
            return self._results.get(run_id)

    def stop(self) -> None:
        with self._lock:
            self._stopped = True
            self._pending = None
        self._pool.shutdown(wait=False, cancel_futures=True)


class TwinService:
    def __init__(self, bus, store: TwinStore, data_dir: Path, estimator=None,
                 timeouts: Timeouts = Timeouts(), occupancy_async: bool = True, occupancy_runner=None):
        self.bus = bus
        self.store = store
        self.data_dir = Path(data_dir)
        self.estimator = estimator
        self.occupancy = occupancy_runner or (
            OccupancyRunner(estimator) if estimator is not None and occupancy_async else None)
        self.timeouts = timeouts
        self.acquisition = DataAcquisition()
        self.control = ControlManager()
        self.dispatcher = CommandDispatcher()
        self.alerts = AlertManager()
        self.reporting = ReportingEvaluation(store)   # daily energy, weekly compliance (UR-PM-01..03)
        self.overrides: dict[str, Override] = {}  # actuator_id -> Override; set by the override API
        self.override_ids: dict[str, int] = {}     # actuator_id -> overrides.id of that Override
        self._override_lock = threading.Lock()     # the API thread writes, the worker reads
        self.degraded = False
        self.paused = False                        # the Simulator holds the twin run between two steps
        self.fast_forward_until: int | None = None  # the Simulator skips the steps before this one
        self.active: ActiveRun | None = None
        self.dropped = 0
        self.step_ms: deque[float] = deque(maxlen=500)   # wall time from complete data to ack
        self.receive_ms: deque[float] = deque(maxlen=500)  # first message of a step -> its ack
        self.gap_ms: deque[float] = deque(maxlen=500)      # our ack -> first message of the next step
        self._queue: queue.Queue = queue.Queue(maxsize=QUEUE_SIZE)
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()

    # ------------------------------------------------------------ lifecycle

    def start(self) -> None:
        for topic_filter in messages.FLOOR_SUBSCRIPTIONS + (messages.STATUS,):
            self.bus.subscribe(topic_filter, self.enqueue)
        try:
            restored = self.store.active_run()
        except Exception:
            log.exception("twin: could not read the active run")
            restored = None
        if restored:
            self._queue.put(("activate", restored))
        self._thread = threading.Thread(target=self._work, name="twin-worker", daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 5.0) -> None:
        self._stop.set()
        if self.occupancy is not None:
            self.occupancy.stop()
        if self._thread is not None:
            self._thread.join(timeout)

    def enqueue(self, topic: str, payload: bytes) -> None:
        """MQTT handler: hand the message to the worker; never block the network thread."""
        try:
            self._queue.put_nowait(("message", (topic, payload)))
        except queue.Full:
            self.dropped += 1
            if self.dropped % 1000 == 1:
                log.error("twin: queue full, %s messages dropped so far", self.dropped)

    # ------------------------------------------------------------ run control (API thread)

    def start_run(self, scenario_id: str, run_type: str, speed_up: int) -> dict[str, Any]:
        with self._lock:
            # IF-06 / SDD 5.3: one run at a time, of either kind (the Simulator answers run_active
            # too, but then a Baseline Run request would sit in the run record as "rejected").
            active = self.store.active_run(mode=None)
            if active is not None:
                raise RunConflict(f"run {active[0]!r} is already active")
            files = self.store.ensure_scenario(scenario_id, self.data_dir)
            stamp = time.strftime("%Y%m%d-%H%M%S")
            run_id = f"{run_type}-{files.scenario_id}-{stamp}"[:64]
            request_id = f"r-{uuid.uuid4().hex[:12]}"
            self.store.create_run(run_id, request_id, files, run_type, speed_up)
            if run_type == "twin":
                # Activate before publishing, so no message of the run is missed.
                self._queue.put(("activate", (run_id, files.scenario_id, speed_up)))
            self.bus.publish(messages.CONTROL, messages.control_start(request_id, run_id, files.scenario_id,
                                                                      run_type, speed_up))
            return {"run_id": run_id, "request_id": request_id, "state": "requested"}

    def stop_run(self, run_id: str) -> dict[str, Any]:
        request_id = f"r-{uuid.uuid4().hex[:12]}"
        self.store.add_request(request_id, run_id, "stop")
        self.bus.publish(messages.CONTROL, messages.control_stop(request_id, run_id))
        return {"run_id": run_id, "request_id": request_id}

    # ------------------------------------------------------------ overrides (API thread, UR-RC-03..05)

    def create_override(self, user, actuator_id: str, operating_state: str | None,
                        setpoint_c: float | None) -> dict[str, Any]:
        """A time-boxed Occupant override of one Actuator of the Occupant's own Room.

        It is opened at the newest step's Simulated Time (``starts_at``) and lasts the Operator's
        override duration, counted from when it can first take effect: the next step, or the end
        of the 10 min rule if that holds the AC longer. Counting from the request would let a short
        override (1 min, or less than the hold) run out before the ControlManager ever sent it.
        """
        run = self.active
        if run is None or run.last_clock_at is None:
            raise OverrideRejected(409, "No twin run is going")
        room_id, _, kind = actuator_id.rpartition(".")
        if user.room_id != room_id:
            raise OverrideRejected(403, "Only the Room's own Occupant may override its devices")
        current = self.acquisition.actuators.get(actuator_id)
        if current is None:
            raise OverrideRejected(404, f"Unknown actuator {actuator_id!r}")
        if setpoint_c is not None:
            if kind != "ac":
                raise OverrideRejected(422, "Only an air conditioner has a Setpoint")
            setpoint_c = round(min(max(setpoint_c, SETPOINT_RANGE_C[0]), SETPOINT_RANGE_C[1]), 1)   # UR-CT-08
        now = run.last_clock_at
        changes_state = kind == "ac" and operating_state is not None and operating_state != current.operating_state
        held_until = self.control.hold_until(actuator_id, now) if changes_state else None
        takes_effect = max(now + STEP, held_until or now)        # the first control cycle that may send it
        ends_at = takes_effect + timedelta(minutes=run.inputs.settings.override_minutes)
        with self._override_lock:
            active = self.overrides.get(actuator_id)
            if active is not None and active.ends_at > now:
                raise OverrideRejected(409, f"An override of {actuator_id} is already active")
            override_id = self.store.add_override(run.run_id, actuator_id, user_row(user), operating_state,
                                                  setpoint_c, now, ends_at)
            self.overrides[actuator_id] = Override(actuator_id, operating_state, setpoint_c, ends_at)
            self.override_ids[actuator_id] = override_id
        return {"override_id": override_id, "state": "held" if held_until else "pending",
                "starts_at": now, "ends_at": ends_at, "command_id": None, "held_until": held_until}

    def end_override(self, user, override_id: int) -> None:
        """Cancel an override before its end; control returns to the twin from the next step."""
        row = self.store.override(override_id)
        if row is None:
            raise OverrideRejected(404, f"Unknown override {override_id}")
        if user.room_id != row["actuator_id"].rpartition(".")[0]:
            raise OverrideRejected(403, "Only the Room's own Occupant may end its overrides")
        run = self.active
        now = run.last_clock_at if run is not None and run.run_id == row["run_id"] else None
        with self._override_lock:
            if now is not None and row["ends_at"] > now:
                self.store.end_override(override_id, now, user_row(user))
            if self.override_ids.get(row["actuator_id"]) == override_id:
                self.overrides.pop(row["actuator_id"], None)
                self.override_ids.pop(row["actuator_id"], None)

    def list_overrides(self, run_id: str | None = None, room_id: str | None = None) -> dict[str, Any]:
        """Overrides of a run (the followed one by default) with their state now:
        held (waiting for the 10 min rule), pending (Command not confirmed yet), active, ended."""
        run = self.active
        run_id = run_id or (run.run_id if run else None)
        if run_id is None:
            return {"run_id": None, "items": []}
        now = run.last_clock_at if run is not None and run.run_id == run_id else None
        items = []
        for r in self.store.overrides(run_id):
            room = r["actuator_id"].rpartition(".")[0]
            if room_id is not None and room != room_id:
                continue
            reported = self.acquisition.actuators.get(r["actuator_id"]) if now is not None else None
            held_until = None
            if now is None or r["ends_at"] <= now:
                state = "ended"
            elif r["confirmed_at"] is not None or (r["command_id"] is None and reported is not None
                                                   and _holds(r, reported)):
                state = "active"
            else:
                if r["command_id"] is None and r["actuator_id"].endswith(".ac"):
                    held_until = self.control.hold_until(r["actuator_id"], now)
                state = "held" if held_until else "pending"
            items.append({"override_id": r["id"], "actuator_id": r["actuator_id"], "room_id": room,
                          "user_id": r["user_id"], "operating_state": r["state"], "setpoint_c": r["setpoint_c"],
                          "starts_at": r["starts_at"], "ends_at": r["ends_at"], "state": state,
                          "ended_by": r["ended_by"], "ended_at": r["ends_at"] if r["ended_by"] else None,
                          "command_id": r["command_id"], "held_until": held_until})
        return {"run_id": run_id, "items": items}

    def reload_settings(self) -> None:
        """The Operator changed the settings: the worker reads them before the next step."""
        self._queue.put(("reload", None))

    # ------------------------------------------------------------ pause and fast-forward (IF-06)

    def _following(self, run_id: str) -> ActiveRun:
        run = self.active
        if run is None or run.run_id != run_id:
            raise RunConflict(f"run {run_id!r} is not the twin run being followed")
        return run

    def pause_run(self, run_id: str) -> dict[str, Any]:
        """Hold the twin run at the next step boundary; no step is missed and none counts as late."""
        self._following(run_id)
        request_id = f"r-{uuid.uuid4().hex[:12]}"
        self.paused = True
        self._remember_paused(run_id, True)
        self.bus.publish(messages.CONTROL, messages.control_pause(request_id, run_id))
        return {"run_id": run_id, "request_id": request_id, "paused": True}

    def resume_run(self, run_id: str) -> dict[str, Any]:
        run = self._following(run_id)
        request_id = f"r-{uuid.uuid4().hex[:12]}"
        run.last_ack_wall = time.monotonic()       # the clock time-out counts from now
        self.paused = False
        self._remember_paused(run_id, False)
        self.bus.publish(messages.CONTROL, messages.control_resume(request_id, run_id))
        return {"run_id": run_id, "request_id": request_id, "paused": False}

    def _remember_paused(self, run_id: str, paused: bool) -> None:
        """Keep the flag in the database so a restart of the backend still knows the run is held."""
        try:
            self.store.set_paused(run_id, paused)
        except Exception:
            log.exception("twin: could not save paused=%s of run %s", paused, run_id)

    def fast_forward(self, run_id: str, minutes: int) -> dict[str, Any]:
        """Skip the next ``minutes`` simulated minutes: the Simulator computes them at once with the
        schedule running the devices and publishes nothing; the twin goes on from the step after."""
        run = self._following(run_id)
        if self.paused:
            raise RunConflict(f"run {run_id!r} is paused; resume it before fast-forwarding")
        until_step = run.last_done + 1 + minutes
        request_id = f"r-{uuid.uuid4().hex[:12]}"
        self.fast_forward_until = until_step
        self.bus.publish(messages.CONTROL, messages.control_fast_forward(request_id, run_id, until_step))
        return {"run_id": run_id, "request_id": request_id, "until_step": until_step}

    def liveness(self, run_id: str) -> dict[str, bool]:
        """Whether the floor data of a run is current: the run is followed, a step was
        acknowledged in the last 10 s of wall time (or the run is paused) and EcoTwin is not Degraded."""
        active = self.active
        following = active is not None and active.run_id == run_id
        recent = following and (self.paused or time.monotonic() - active.last_ack_wall < 10.0)
        return {"live": bool(recent and not self.degraded), "degraded": bool(following and self.degraded),
                "paused": bool(following and self.paused)}

    def status(self) -> dict[str, Any]:
        active = self.active
        ms = sorted(self.step_ms)
        return {
            "active_run": active.run_id if active else None,
            "last_step": active.last_done if active else None,
            "degraded": self.degraded,
            "paused": self.paused,
            "fast_forward_until_step": self.fast_forward_until,
            "queue": self._queue.qsize(),
            "dropped_messages": self.dropped,
            "pending_commands": len(self.dispatcher.pending),
            "occupancy_step": self.occupancy.latest(active.run_id)[0] if self.occupancy and active else None,
            "occupancy_skipped": self.occupancy.skipped if self.occupancy else None,
            "step_ms_median": round(ms[len(ms) // 2], 1) if ms else None,
            "step_ms_p95": round(ms[int(len(ms) * 0.95)], 1) if ms else None,
            "receive_ms_median": _median(self.receive_ms),
            "gap_ms_median": _median(self.gap_ms),
        }

    # ------------------------------------------------------------ worker

    def _work(self) -> None:
        while not self._stop.is_set():
            try:
                kind, item = self._queue.get(timeout=0.05)
            except queue.Empty:
                kind = None
            try:
                if kind == "message":
                    self._on_message(*item)
                elif kind == "activate":
                    self._activate(*item)
                elif kind == "reload" and self.active is not None:
                    self._load_inputs(self.active)
                self._check_timeouts()
            except Exception:
                log.exception("twin: worker error")

    def _activate(self, run_id: str, scenario_id: str, speed_up: int = 600) -> None:
        self.active = ActiveRun(run_id, scenario_id, speed_up)
        try:
            known = self.store.reference_ids()
        except Exception:
            log.exception("twin: could not read the reference ids; floor data is not checked against them")
            known = None
        self.acquisition.reset(known)
        self.control.reset()
        self.dispatcher.reset()
        self.alerts.reset()
        with self._override_lock:
            self.overrides.clear()
            self.override_ids.clear()
        self._load_inputs(self.active)
        self.reporting.reset(run_id, self.active.inputs.settings.rooms)
        self._restore(self.active)
        self.degraded = False
        self.paused = self._stored_paused(run_id)
        self.fast_forward_until = None
        log.info("twin: following run %s (scenario %s)", run_id, scenario_id)

    def _stored_paused(self, run_id: str) -> bool:
        try:
            return bool(self.store.is_paused(run_id))
        except Exception:
            log.exception("twin: could not read the paused flag of run %s", run_id)
            return False

    def _restore(self, run: ActiveRun) -> None:
        """After a restart in the middle of a run: the open Alerts and the last Operating State
        change of every AC come back from the tables, so no Alert is raised twice and the
        10 min rule is not reset."""
        try:
            alerts, ac_changes = self.store.restore_state(run.run_id)
        except Exception:
            log.exception("twin: could not restore the state of run %s", run.run_id)
            return
        for alert_id, kind, room_id, sensor_id, actuator_id, message in alerts:
            self.alerts.active[alert_rules.key_of(kind, room_id, sensor_id, actuator_id, message)] = alert_id
        self.control.restore(ac_changes)
        try:
            open_overrides = self.store.open_overrides(run.run_id)
        except Exception:
            log.exception("twin: could not restore the overrides of run %s", run.run_id)
            return
        with self._override_lock:
            for o in open_overrides:
                self.overrides[o["actuator_id"]] = Override(o["actuator_id"], o["state"], o["setpoint_c"], o["ends_at"])
                self.override_ids[o["actuator_id"]] = o["id"]

    def _load_inputs(self, run: ActiveRun) -> None:
        try:
            run.inputs = self.store.control_inputs(run.scenario_id)
            run.settings_version += 1
            self.reporting.limits(run.inputs.settings.rooms)
        except Exception:
            log.exception("twin: could not read settings and Timetable; using defaults")

    def _deactivate(self, reason: str) -> None:
        if self.active:
            log.info("twin: run %s %s", self.active.run_id, reason)
        self.active = None
        self.degraded = False
        self.paused = False
        self.fast_forward_until = None

    def _on_message(self, topic: str, payload: bytes) -> None:
        if topic == messages.STATUS:
            self._on_status(payload)
            return
        try:
            msg = messages.parse_floor(topic, payload)
        except MessageError as exc:
            log.warning("twin: dropped message on %s: %s", topic, exc)
            return
        run = self.active
        if run is None or msg.run_id != run.run_id or msg.step <= run.last_done:
            return      # another run, or a step already closed (late or repeated message)
        buffer = run.buffers.get(msg.step)
        if buffer is None:
            buffer = run.buffers[msg.step] = StepBuffer(msg.step)
            if run.last_done >= 0 and msg.step == run.last_done + 1:
                self.gap_ms.append((buffer.first_wall - run.last_ack_wall) * 1000)
        if msg.kind == "clock":
            buffer.expected, buffer.clock_at, buffer.clock_wall = msg.data_messages, msg.simulated_at, time.monotonic()
            run.speed_up = msg.speed_up or run.speed_up
        else:
            self.acquisition.add(buffer, msg)
        if buffer.complete:
            self._close_step(run, buffer, complete=True)

    def _on_status(self, payload: bytes) -> None:
        try:
            status = messages.parse_status(payload)
        except MessageError as exc:
            log.warning("twin: dropped status: %s", exc)
            return
        state = self.store.apply_status(status.run_id, status.request_id, status.state, status.reason)
        log.info("twin: run %s is %s (%s)", status.run_id, status.state if status.state == "paused" else state,
                 status.reason)
        if self.active and status.run_id == self.active.run_id:
            if status.state == "paused":
                self.paused = True
            elif status.state == "running" and status.reason == "resumed" and self.paused:
                self.paused = False
                self.active.last_ack_wall = time.monotonic()
        if self.active and status.run_id == self.active.run_id and state in ("finished", "failed", "rejected"):
            if state == "finished":
                self.reporting.run_ended(status.run_id)     # the last day and week get their figures
            self._deactivate(state)

    def _close_step(self, run: ActiveRun, buffer: StepBuffer, complete: bool) -> None:
        started = time.monotonic()
        step = buffer.step
        for older in [k for k in run.buffers if k < step]:   # a later step closed first: drop the rest
            del run.buffers[older]
        del run.buffers[step]
        run.last_done = step
        if self.fast_forward_until is not None and step + 1 >= self.fast_forward_until:
            self.fast_forward_until = None
        confirmed = self.dispatcher.confirm(self.acquisition.actuators)
        try:
            self.store.write_step(buffer, confirmed, buffer.clock_at)
        except Exception:
            # Without the step's data EcoTwin must not decide: Degraded, acknowledge with 0.
            log.exception("twin: could not write step %s: Degraded", step)
            self.degraded, complete = True, False

        commands: list[tuple[str, dict]] = []
        self.control.card_reads(buffer.rows["card_read_events"], run.inputs)
        if complete:
            if self.degraded:
                log.info("twin: step %s complete, leaving the Degraded state", step)
            self.degraded = False
            run.occupancy = self._occupancy(run, step, buffer)
            if step % 60 == 0:
                self._load_inputs(run)          # settings changed by the Operator take effect within an hour
            run.inputs.overrides = self._current_overrides(buffer.clock_at)
            decisions = self.control.decide(self.acquisition.rooms, self.acquisition.actuators,
                                            run.occupancy, buffer.clock_at, run.inputs, self.dispatcher.pending)
            commands, rows = self.dispatcher.close_step(run.run_id, step, buffer.clock_at, decisions)
            try:
                self.store.add_commands(rows)
            except Exception:
                # A Command that is not on record (audit, Recommendation) is not sent.
                log.exception("twin: could not store the Commands of step %s; none sent", step)
                self.dispatcher.forget([r["id"] for r in rows])
                commands = []
            for topic, body in commands:
                self.bus.publish(topic, body)
        self.bus.publish(messages.ack_topic(run.run_id), messages.ack(run.run_id, step, len(commands)))
        run.last_ack_wall = time.monotonic()
        run.last_clock_at = buffer.clock_at or run.last_clock_at
        self._alerts(run, buffer.clock_at)
        self.reporting.step_closed(run.run_id, buffer.clock_at)   # after the ack: a day's end never delays a step
        self.step_ms.append((run.last_ack_wall - started) * 1000)
        self.receive_ms.append((run.last_ack_wall - buffer.first_wall) * 1000)
        if step % 500 == 0:
            log.info("twin: run %s step %s, %s", run.run_id, step, self.status())

    def _current_overrides(self, now) -> dict[str, Override]:
        """Overrides still running at ``now``; ended ones are dropped, so control returns to the twin."""
        with self._override_lock:
            if now is not None:
                for actuator_id in [a for a, o in self.overrides.items() if o.ends_at <= now]:
                    del self.overrides[actuator_id]
                    self.override_ids.pop(actuator_id, None)
            return dict(self.overrides)

    def _alerts(self, run: ActiveRun, now) -> None:
        """Raise and clear Alerts after the acknowledgement, so they never delay a step."""
        if now is None:
            return
        if run.first_at is None:
            from datetime import timedelta
            run.first_at = now - timedelta(seconds=60)
        acq = self.acquisition
        # Every Sensor of the reference tables: temperature/humidity, air quality, window contact and
        # energy meter (UR-DA-07). Without the tables, those seen so far.
        sensors = set(acq.known["sensors"]) if acq.known else set(acq.sensor_at)
        rooms = acq.rooms
        try:
            holding = self.alerts.conditions(
                now, rooms, acq.actuators,
                lambda r: self.control.occupied(r, rooms[r], run.occupancy, run.inputs, now),
                run.inputs.settings.limits, lambda r: self.control.window_open_with_ac_for(r, now),
                sensors, acq.sensor_at, run.first_at, self.degraded, self.control.intends_on,
                run.estimate.capacity_exceeded if run.estimate is not None else None)
            raised, cleared = self.alerts.evaluate(now, holding)
            ids = self.store.alert_changes(self.alerts.rows(run.run_id, now, raised),
                                           [self.alerts.active[k] for k in cleared], now)
        except Exception:
            log.exception("twin: Alert evaluation failed")
            return
        for condition, alert_id in zip(raised, ids):
            self.alerts.active[condition.key] = alert_id
        for key in cleared:
            self.alerts.active.pop(key, None)

    def _step_update(self, run: ActiveRun, buffer: StepBuffer) -> StepUpdate | None:
        """Step k complete: the TwinStateManager's floor state goes to the OccupancyEstimator
        (SDD Table 8; the in-memory Room state lives in DataAcquisition)."""
        contiguous = run.last_submitted is not None and buffer.step == run.last_submitted + 1
        run.last_submitted = buffer.step
        return self.acquisition.step_update(run.run_id, run.scenario_id, buffer, run.settings_version,
                                            contiguous, FRESH_FOR)

    def _occupancy(self, run: ActiveRun, step: int, buffer: StepBuffer | None = None) -> dict[str, str]:
        """Start the estimate of this step and return the newest finished one."""
        update = self._step_update(run, buffer) if buffer is not None else None
        if self.occupancy is None:
            return self._estimate(run, step, update) or run.occupancy
        try:
            if step % OCCUPANCY_EVERY_STEPS == 0:
                self.occupancy.submit(run.run_id, run.scenario_id, step, update)
        except Exception:   # e.g. the estimator process died: keep the lockstep going without it
            log.exception("twin: occupancy estimator unavailable; continuing without new estimates")
            self.occupancy = None
            return run.occupancy
        estimated_step, states = self.occupancy.latest(run.run_id)
        if estimated_step is None or step - estimated_step > MAX_ESTIMATE_AGE_STEPS:
            run.estimate = None
            return {}      # too old to trust: control falls back to Timetable/CO2 (control.occupied)
        latest_result = getattr(self.occupancy, "latest_result", None)
        run.estimate = latest_result(run.run_id) if latest_result else None
        return states

    def _estimate(self, run: ActiveRun, step: int, update: StepUpdate | None = None) -> dict[str, str]:
        if self.estimator is None:
            return {}
        try:
            rows = _estimate(self.estimator, run.run_id, run.scenario_id, step, update)
        except Exception:
            log.exception("twin: occupancy estimate of step %s failed", step)
            return {}
        run.estimate = _result(step, rows)
        return {r["room_id"]: r["occupancy_state"] for r in rows}

    def _check_timeouts(self) -> None:
        run = self.active
        if run is None:
            return
        now = time.monotonic()
        step_s = 60.0 / max(1, run.speed_up)
        data_window = self.timeouts.data_window(step_s)
        for buffer in sorted(run.buffers.values(), key=lambda b: b.step):
            if buffer.clock_wall is not None and now - buffer.clock_wall > data_window:
                if not self.degraded:
                    log.warning("twin: step %s has %s of %s data messages after %.1f s: Degraded",
                                buffer.step, len(buffer.message_ids), buffer.expected, data_window)
                self.degraded = True
                self._close_step(run, buffer, complete=False)
        if self.paused:
            return          # a paused run sends no clock; that is not a lost connection
        clock_window = self.timeouts.clock_window(step_s)
        if not self.degraded and run.last_done >= 0 and now - run.last_ack_wall > clock_window:
            log.warning("twin: no clock for step %s within %.1f s: Degraded", run.last_done + 1, clock_window)
            self.degraded = True
            self._alerts(run, run.last_clock_at)      # Connection Alert without waiting for a step
