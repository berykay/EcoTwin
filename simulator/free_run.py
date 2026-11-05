"""SIM_MODE=v1 free run: the floor runs live and publishes what its sensors read.

Two layers:
- hidden: the physics (models/) computes the true state of every Room; it is
  written only to the Evaluation Log, a file nobody else reads during the run;
- exposed: the sensors (generators/sensors.py) add each Room's noise process,
  and only these readings are published over MQTT with the device states,
  windows and the step clock (IF-01 to IF-04, contract section 5).

"Free" means the run does not wait for EcoTwin (no lockstep, no Commands yet):
the devices follow the Manual Behaviour Model and each step takes 60 / speed_up
seconds of wall-clock time.
"""

import json
import logging
import time
from datetime import timedelta

import numpy as np

from generators.evaluation_log import EvaluationLog
from generators.sensors import RoomSensors
from messaging import messages, topics
from models import floor
from models.baseline import manual_device_states
from scenarios import defaults as d

WINDOW_PERIOD_S = 5           # window state every 5 simulated seconds (contract IF-03)


class EnergyMeters:
    """Energy meters per Actuator: report whole Wh as the difference of a counter (UR-SM-19)."""

    def __init__(self):
        self.totals = {}

    def read(self, room_id, energy_wh):
        """Whole Wh used during the step, per Actuator; None stays None (no such device)."""
        whole = {}
        for kind, value in energy_wh.items():
            if value is None:
                whole[kind] = None
                continue
            before = self.totals.get((room_id, kind), 0.0)
            after = before + value
            self.totals[(room_id, kind)] = after
            whole[kind] = int(after) - int(before)
        return whole


def step_messages(ids, run_id, step, simulated_at, results, sensors, meters):
    """All data messages of one step as (topic, body), without the clock."""
    out = []
    step_start = simulated_at - timedelta(seconds=d.STEP_SECONDS)
    for room_id, result in results.items():
        for second in range(0, d.STEP_SECONDS, WINDOW_PERIOD_S):
            out.append((topics.window(run_id, room_id), messages.window(
                ids, run_id, room_id, step, step_start + timedelta(seconds=second), result.window_open)))
        readings = sensors[room_id].read(result)
        out.append((topics.telemetry(run_id, room_id), messages.telemetry(
            ids, run_id, room_id, step, simulated_at, readings)))
        out.append((topics.actuators(run_id, room_id), messages.actuators(
            ids, run_id, room_id, step, simulated_at, result.window_open, result.devices,
            meters.read(room_id, result.energy_wh))))
    return out


def free_run(scenario, run_id, publish, log_path, speed_up=60, noise_seed=42, steps=None,
             publish_from_step=0, sleep=time.sleep, clock=time.monotonic):
    """Run the Scenario live. publish(topic, body_dict) sends one message.

    Steps before publish_from_step are fast-forwarded: the physics runs and the
    Evaluation Log is written, but nothing is published and nobody waits.
    Returns the number of steps run.
    """
    def device_states(room_id, params, step_start):
        return manual_device_states(step_start, params.has_ventilation)

    ids = messages.MessageIds()
    rng = np.random.default_rng(noise_seed)
    sensors = {room: RoomSensors(room, rng) for room in scenario.room_ids}
    meters = EnergyMeters()
    step_wall_s = d.STEP_SECONDS / speed_up

    publish(topics.STATUS, messages.status(ids, run_id, "running"))
    count = 0
    with EvaluationLog(log_path, run_id, scenario, run_type="free") as log:
        for step, simulated_at, results in floor.run_steps(scenario, device_states, steps):
            started = clock()
            for room_id, result in results.items():
                log.write(step, simulated_at, room_id, result)        # hidden layer
            count += 1
            if step < publish_from_step:
                continue                                              # fast-forward
            data = step_messages(ids, run_id, step, simulated_at, results, sensors, meters)
            for topic, body in data:                                  # exposed layer
                publish(topic, body)
            publish(topics.clock(run_id), messages.clock(
                ids, run_id, step, simulated_at, speed_up, len(data)))
            if step % 60 == 0:
                logging.info("step %d, %s", step, simulated_at.isoformat())
            remaining = step_wall_s - (clock() - started)
            if remaining > 0:
                sleep(remaining)
    publish(topics.STATUS, messages.status(ids, run_id, "finished"))
    return count


class MqttPublisher:
    """publish(topic, body) for a connected paho client: JSON, QoS 1, not retained."""

    def __init__(self, client):
        self.client = client
        self.last = None

    def __call__(self, topic, body):
        self.last = self.client.publish(topic, json.dumps(body, separators=(",", ":")),
                                        qos=1, retain=False)

    def flush(self, timeout_s=10):
        """Wait until the last message is delivered (QoS 1 keeps the order)."""
        if self.last is not None:
            self.last.wait_for_publish(timeout=timeout_s)
