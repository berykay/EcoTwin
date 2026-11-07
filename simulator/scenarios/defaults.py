"""Room and Actuator parameters (SDD Table 12) and physical constants.

Room sizes, envelope and source values follow the browser prototype
(prototype/index.html), which was used for the design check of SDD section 6.
They are plausible values, not calibrated against a real building.
"""

import math
from dataclasses import dataclass

STEP_SECONDS = 60

# Air
AIR_DENSITY_KG_M3 = 1.2
AIR_HEAT_CAPACITY_J_KGK = 1005.0
AIR_HEAT_W_PER_M3S = AIR_DENSITY_KG_M3 * AIR_HEAT_CAPACITY_J_KGK  # W/K per m3/s of air
ATMOSPHERIC_PRESSURE_KPA = 91.0   # Ankara, about 900 m above sea level
OUTDOOR_CO2_PPM = 420.0

# Building core (corridor and neighbouring floors), held constant.
CORE_TEMPERATURE_C = 19.0
# Every Room at the start of a run: air and walls at this temperature, CO2,
# PM2.5 and humidity equal to outdoors.
INITIAL_TEMPERATURE_C = 18.0

# People (per person)
CO2_PER_PERSON_M3_S = 5.2e-6          # 0.0052 L/s, seated adult
SENSIBLE_HEAT_PER_PERSON_W = 75.0
MOISTURE_PER_PERSON_G_S = 0.0139      # about 50 g/h

# Air flows
WINDOW_OPEN_ACH = 4.0                 # extra air changes per hour with the window open
PM25_DEPOSITION_ACH = 0.2             # particles settling on surfaces
# Share of outdoor PM2.5 that gets in with each air path.
PM25_PENETRATION_INFILTRATION = 0.8   # typical for leaks in buildings (indoor PM2.5 mass-balance studies)
PM25_PENETRATION_WINDOW = 1.0
PM25_PENETRATION_VENTILATION = 0.3    # supply filter of the ventilation unit
VENTILATION_HEAT_RECOVERY = 0.7       # share of exhaust heat the ventilation unit returns

# Actuators (SDD Table 12)
AC_COP = 3.0
VENTILATION_FLOW_M3_H = 1200.0
VENTILATION_POWER_W = 300.0
PURIFIER_CADR_M3_H = 300.0
PURIFIER_POWER_W = 40.0


@dataclass(frozen=True)
class RoomParameters:
    kind: str                       # head, office or classroom
    volume_m3: float
    infiltration_ach: float         # air changes per hour through leaks
    envelope_ua_w_k: float          # walls and windows to outdoors
    air_mass_ua_w_k: float          # room air to its walls, floor and furniture
    mass_core_ua_w_k: float         # walls to the building core
    air_capacity_j_k: float         # room air plus furniture
    mass_capacity_j_k: float        # walls, floor and ceiling
    ac_capacity_w: float            # thermal capacity of the air conditioner
    ac_fan_w: float                 # indoor fan of the air conditioner while On
    has_ventilation: bool
    pm25_per_person_ug_h: float     # particles brought in or raised by people


def _room(kind, volume_m3, infiltration_ach, envelope_ua_w_k, internal_ua_w_k,
          ac_capacity_w, ac_fan_w, has_ventilation, pm25_per_person_ug_h):
    return RoomParameters(
        kind=kind,
        volume_m3=volume_m3,
        infiltration_ach=infiltration_ach,
        envelope_ua_w_k=envelope_ua_w_k,
        # The prototype has one internal conductance from room air to the core.
        # Here it is split in two nodes; 3x and 1x give about the same total.
        air_mass_ua_w_k=3 * internal_ua_w_k,
        mass_core_ua_w_k=internal_ua_w_k,
        air_capacity_j_k=6000.0 * volume_m3,
        mass_capacity_j_k=60000.0 * volume_m3,
        ac_capacity_w=ac_capacity_w,
        ac_fan_w=ac_fan_w,
        has_ventilation=has_ventilation,
        pm25_per_person_ug_h=pm25_per_person_ug_h,
    )


#                       kind        volume ach  envelope internal AC     fan  vent   PM
HEAD_OFFICE = _room("head",       75,   1.0,  28,      55,      3500,  35, False, 15)
FACULTY_OFFICE = _room("office",  45,   1.0,  20,      45,      2500,  30, False, 15)
CLASSROOM = _room("classroom",    210,  0.4,  90,      120,     7000,  90, True,  45)


def room_parameters(room_id):
    """Parameters of a Room from its id (head-office, office-N, classroom-N)."""
    if room_id == "head-office":
        return HEAD_OFFICE
    if room_id.startswith("office-"):
        return FACULTY_OFFICE
    if room_id.startswith("classroom-"):
        return CLASSROOM
    raise ValueError(f"unknown room id {room_id!r}")


def default_outdoor_pm25_ugm3(hour):
    """Outdoor PM2.5 when the weather file has none: morning and evening peaks
    of traffic and heating (shape of the prototype's profile)."""
    return (12.0 + 9.0 * math.exp(-((hour - 8.5) / 1.6) ** 2)
            + 11.0 * math.exp(-((hour - 20.0) / 2.0) ** 2))
