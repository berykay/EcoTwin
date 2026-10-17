"""Constants defining the fixed demo-v1 room, its model parameters and MQTT contract.

The parameters below drive a deliberately simple, explainable single-zone room
model (see ``models/room.py`` and ``simulator/README.md``). They are chosen to be
plausible for a classroom so the demo behaves sensibly; they are NOT calibrated
against a real building, and the outputs must not be presented as measurements.
"""

from dataclasses import dataclass

SCHEMA_VERSION = 1
SCENARIO_ID = "demo-v1"
ROOM_ID = "demo-room"
TELEMETRY_TOPIC = "ecotwin/demo/telemetry"
COMMAND_TOPIC = "ecotwin/demo/commands/demo-room"

# One telemetry sample advances the simulated clock by this many seconds.
SIM_STEP_SECONDS = 60.0

# The backend rejects telemetry outside these ranges (backend/app/schemas/demo.py).
# The model must stay inside them by construction; tests check this.
BACKEND_CO2_RANGE_PPM = (350.0, 5000.0)
BACKEND_TEMPERATURE_RANGE_C = (-20.0, 60.0)

AIR_DENSITY_KG_M3 = 1.2
AIR_HEAT_CAPACITY_J_KGK = 1005.0


@dataclass(frozen=True)
class RoomParameters:
    """Inputs of the demo room model. Units are part of every name."""

    # Geometry: a 10 m x 8 m classroom with a 3 m ceiling.
    volume_m3: float = 240.0

    # Outdoor conditions, held constant for the whole run.
    outdoor_co2_ppm: float = 420.0
    outdoor_temperature_c: float = 12.0

    # Air change per hour through leaks/closed windows (always present) and the
    # extra air change supplied by the ventilation unit when it is on.
    infiltration_ach: float = 0.5
    fan_ach: float = 5.5
    # Share of exhaust heat the ventilation unit returns to the supply air.
    fan_heat_recovery: float = 0.7

    # Internal demo occupancy. It only creates the CO2/heat source; it is never
    # published in telemetry and is not a real or predicted headcount.
    demo_occupants: int = 24
    co2_per_person_l_s: float = 0.0052
    sensible_heat_per_person_w: float = 75.0

    # Constant heating input and envelope conductance (walls, windows, roof).
    heating_w: float = 2460.0
    envelope_ua_w_k: float = 300.0
    # Effective heat capacity of air plus furniture/inner surfaces. Larger values
    # make temperature react more slowly.
    thermal_capacity_j_k: float = 2.0e6

    start_co2_ppm: float = 1100.0
    start_temperature_c: float = 22.0


DEMO_PARAMETERS = RoomParameters()
