"""The floor: Rooms, their state, and the step loop (UR-SM-06, UR-SM-22).

A step k covers [start + 60 k, start + 60 (k + 1)). Occupancy and window
events inside the step take effect for the whole step; the values reported
for the step are those at its end. Device states are fixed during a step
(Commands are applied at step boundaries).
"""

from dataclasses import dataclass
from datetime import timedelta

from models.air import (co2_step, humidity_ratio_g_kg, humidity_ratio_step, pm25_step,
                        relative_humidity_pct)
from models.hvac import air_flows_m3_s, energy_wh, outdoor_ua_w_k
from models.thermal import ac_heat_w, thermal_step
from scenarios import defaults as d
from scenarios.defaults import room_parameters
from scenarios.loader import weather_at


@dataclass(frozen=True)
class RoomState:
    """True (noise-free) state of one Room."""

    air_c: float
    mass_c: float
    co2_ppm: float
    pm25_ugm3: float
    humidity_g_kg: float

    def relative_humidity_pct(self):
        return relative_humidity_pct(self.humidity_g_kg, self.air_c)


@dataclass(frozen=True)
class StepResult:
    """What one Room did during one step."""

    state: RoomState
    headcount: int
    window_open: bool
    devices: object              # hvac.DeviceStates
    energy_wh: dict              # per Actuator, None if the Room has no such device


def initial_state(weather):
    """Start of a run: air and walls at INITIAL_TEMPERATURE_C, air like outdoors."""
    return RoomState(
        air_c=d.INITIAL_TEMPERATURE_C,
        mass_c=d.INITIAL_TEMPERATURE_C,
        co2_ppm=d.OUTDOOR_CO2_PPM,
        pm25_ugm3=weather.pm25_ugm3,
        humidity_g_kg=humidity_ratio_g_kg(weather.relative_humidity_pct, weather.temperature_c),
    )


def step_room(state, params, weather, people, window_open, devices, dt_s=d.STEP_SECONDS):
    """Advance one Room by one step. Returns (new state, AC heat in W, energy per Actuator)."""
    vent_on = devices.vent_on and params.has_ventilation
    flows = air_flows_m3_s(params, window_open, vent_on)
    total_flow = sum(flows.values())
    loss_ua = outdoor_ua_w_k(params, flows)
    people_heat = people * d.SENSIBLE_HEAT_PER_PERSON_W

    ac = 0.0
    if devices.ac_on:
        ac = ac_heat_w(state.air_c, state.mass_c, params, weather.temperature_c, loss_ua,
                       people_heat, devices.ac_setpoint_c, dt_s)
    air_c, mass_c = thermal_step(state.air_c, state.mass_c, params, weather.temperature_c,
                                 loss_ua, people_heat + ac, dt_s)
    outdoor_ratio = humidity_ratio_g_kg(weather.relative_humidity_pct, weather.temperature_c)
    new_state = RoomState(
        air_c=air_c,
        mass_c=mass_c,
        co2_ppm=co2_step(state.co2_ppm, params.volume_m3, total_flow, people, dt_s),
        pm25_ugm3=pm25_step(state.pm25_ugm3, params.volume_m3, flows, weather.pm25_ugm3,
                            people, params.pm25_per_person_ug_h, devices.purifier_on, dt_s),
        humidity_g_kg=humidity_ratio_step(state.humidity_g_kg, params.volume_m3, total_flow,
                                          outdoor_ratio, people, dt_s),
    )
    return new_state, ac, energy_wh(params, devices, ac, dt_s)


def occupancy_per_step(scenario):
    """Headcount and window state of every Room for every step.

    Returns (headcount, window_open): dicts room_id -> list with one value per step.
    """
    steps = scenario.steps
    headcount = {room: [0] * steps for room in scenario.room_ids}
    window_open = {room: [False] * steps for room in scenario.room_ids}
    current_count = dict.fromkeys(scenario.room_ids, 0)
    current_window = dict.fromkeys(scenario.room_ids, False)

    events = iter(scenario.occupancy)
    event = next(events, None)
    for step in range(steps):
        step_end = scenario.start + timedelta(seconds=d.STEP_SECONDS * (step + 1))
        while event is not None and event.time < step_end:
            if event.event == "arrive":
                current_count[event.room_id] += event.count
            elif event.event == "leave":
                current_count[event.room_id] -= event.count
            elif event.event == "window_open":
                current_window[event.room_id] = True
            elif event.event == "window_close":
                current_window[event.room_id] = False
            event = next(events, None)
        for room in scenario.room_ids:
            headcount[room][step] = current_count[room]
            window_open[room][step] = current_window[room]
    return headcount, window_open


def run_steps(scenario, device_states, steps=None):
    """Run the floor through the Scenario one whole step at a time.

    Yields (step, simulated_at, results) with results = {room_id: StepResult} in
    the order of scenario.room_ids; simulated_at is the end of the step.
    device_states(room_id, params, step_start) -> hvac.DeviceStates is asked for
    every Room when its step is computed, so a caller that changes the device
    states between two yields (a Twin Run applying Commands) affects the next step.
    steps: run only the first `steps` steps (default: the whole Scenario).
    """
    steps = scenario.steps if steps is None else steps
    params = {room: room_parameters(room) for room in scenario.room_ids}
    headcount, window_open = occupancy_per_step(scenario)
    first_weather = weather_at(scenario, scenario.start)
    states = {room: initial_state(first_weather) for room in scenario.room_ids}

    for step in range(steps):
        step_start = scenario.start + timedelta(seconds=d.STEP_SECONDS * step)
        weather = weather_at(scenario, step_start)
        results = {}
        for room in scenario.room_ids:
            devices = device_states(room, params[room], step_start)
            people = headcount[room][step]
            window = window_open[room][step]
            states[room], _, energy = step_room(states[room], params[room], weather,
                                                people, window, devices)
            results[room] = StepResult(states[room], people, window, devices, energy)
        yield step, step_start + timedelta(seconds=d.STEP_SECONDS), results


def run(scenario, device_states, on_step, steps=None):
    """Run the floor through the Scenario.

    on_step(step, simulated_at, room_id, StepResult) is called for every Room and
    step, in step order; see run_steps for the other arguments.
    """
    for step, simulated_at, results in run_steps(scenario, device_states, steps):
        for room, result in results.items():
            on_step(step, simulated_at, room, result)
