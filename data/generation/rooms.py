"""Hand-made Gaussian mixture of every Room.

Each Room has its own list of Components (Gaussians). A Component is one
typical situation of the room, e.g. "winter, heated, comfortable" or
"summer, AC off, hot and humid". Every occupied Component says what we intend
with `comfortable`; the tests check that the comfort score at its mean agrees.
Empty Components (occupied=False) are not checked: nobody is there to feel it.
Every Room needs an empty Component in every season, because at night only
empty Components may be drawn (timeseries.py).

All numbers are synthetic and hand-picked for an Ankara university floor.
They are not measurements. Edit them here to tune the generated data;
`python generate.py --summary` prints the comfort score of every mean.

Room ids follow the design document: head-office, office-1..6, classroom-1..2.
"""

from dataclasses import dataclass, field, replace

# Order of the columns the mixture generates.
VARIABLES = (
    "outdoor_temperature_c",
    "temperature_c",
    "relative_humidity_pct",
    "co2_ppm",
    "pm25_ugm3",
)


@dataclass(frozen=True)
class Component:
    name: str
    season: str            # winter, summer or transition (spring/autumn)
    weight: float          # relative; the weights of a Room need not sum to 1
    comfortable: bool      # what we intend; checked against the comfort score
    mean: dict
    std: dict
    # Correlations between pairs of variables; pairs not listed are 0.
    correlations: dict = field(default_factory=dict)
    occupied: bool = True  # False = empty room in standby


def tweak(component, weight=None, **mean_changes):
    """Copy of a component with another weight and/or some mean values replaced."""
    return replace(
        component,
        weight=component.weight if weight is None else weight,
        mean={**component.mean, **mean_changes},
    )


# --- Correlation sets ----------------------------------------------------------
# Occupied room: warmer outside -> warmer inside; heating dries the air
# (T up, RH down); people raise CO2, heat and moisture together.
OCCUPIED = {
    ("outdoor_temperature_c", "temperature_c"): 0.3,
    ("temperature_c", "relative_humidity_pct"): -0.3,
    ("temperature_c", "co2_ppm"): 0.3,
    ("relative_humidity_pct", "co2_ppm"): 0.3,
}
# Ankara winters: the colder the day, the more heating smoke (PM2.5).
OCCUPIED_WINTER = {**OCCUPIED, ("outdoor_temperature_c", "pm25_ugm3"): -0.4}
# Open window: room follows the outside; more air -> less CO2, more outdoor PM.
WINDOW_OPEN = {
    ("outdoor_temperature_c", "temperature_c"): 0.6,
    ("outdoor_temperature_c", "pm25_ugm3"): -0.3,
    ("co2_ppm", "pm25_ugm3"): -0.2,
}
# Empty room in standby: only follows the outside.
EMPTY = {("outdoor_temperature_c", "temperature_c"): 0.5}


def component(name, season, weight, comfortable, correlations,
              outdoor, temperature, humidity, co2, pm25, occupied=True):
    """Short way to write a Component: each sensor is a (mean, std) pair."""
    pairs = dict(zip(VARIABLES, (outdoor, temperature, humidity, co2, pm25)))
    return Component(
        name=name,
        season=season,
        weight=weight,
        comfortable=comfortable,
        mean={key: pair[0] for key, pair in pairs.items()},
        std={key: pair[1] for key, pair in pairs.items()},
        correlations=correlations,
        occupied=occupied,
    )


# --- Empty room components (all rooms) ----------------------------------------
# Standby: no people, so CO2 near outdoor level; AC off, so the room drifts
# towards the outside. Outdoor values are a bit cooler: these cover the night.
#                                                                 outdoor    temp        RH        CO2         PM2.5
EMPTY_WINTER = component(
    "winter_empty_standby", "winter", 0.10, False, EMPTY,         (-1, 5),   (19.0, 1.0), (40, 4), (440, 25),  (8, 3), occupied=False)
EMPTY_SUMMER = component(
    "summer_empty_standby", "summer", 0.10, False, EMPTY,         (22, 4),   (27.0, 1.0), (50, 5), (440, 25),  (8, 3), occupied=False)
EMPTY_TRANSITION = component(
    "transition_empty_standby", "transition", 0.10, False, EMPTY, (10, 4),   (20.5, 1.0), (45, 5), (440, 25),  (8, 3), occupied=False)
EMPTY_ALL_SEASONS = [EMPTY_WINTER, EMPTY_SUMMER, EMPTY_TRANSITION]

# --- Faculty office components ------------------------------------------------
#                                                                 outdoor    temp        RH        CO2         PM2.5
OFFICE_WINTER_HEATED = component(
    "winter_heated", "winter", 0.30, True, OCCUPIED_WINTER,       (2, 4),    (23.8, 0.7), (33, 4), (650, 90),  (12, 4))
OFFICE_WINTER_OVERHEATED = component(
    "winter_overheated_dry", "winter", 0.08, False, OCCUPIED_WINTER, (0, 4), (29.0, 0.6), (22, 3), (1000, 120), (14, 5))
OFFICE_WINDOW_OPEN = component(
    "winter_window_open", "winter", 0.05, False, WINDOW_OPEN,     (0, 3),    (18.0, 1.0), (30, 4), (480, 40),  (30, 8))
OFFICE_SUMMER_COOLED = component(
    "summer_cooled", "summer", 0.25, True, OCCUPIED,              (30, 3),   (25.0, 0.6), (45, 5), (600, 80),  (9, 3))
OFFICE_SUMMER_HOT = component(
    "summer_hot_humid", "summer", 0.07, False, OCCUPIED,          (34, 2.5), (30.5, 0.8), (55, 5), (750, 100), (10, 3))
OFFICE_TRANSITION = component(
    "transition_mild", "transition", 0.25, True, OCCUPIED,        (15, 4),   (24.5, 0.7), (42, 5), (620, 80),  (10, 3))
SMOG_EPISODE = component(
    "winter_smog_episode", "winter", 0.05, False, OCCUPIED_WINTER, (-3, 3),  (23.0, 0.7), (34, 4), (800, 100), (60, 10))

OFFICE = [
    OFFICE_WINTER_HEATED,
    OFFICE_WINTER_OVERHEATED,
    OFFICE_WINDOW_OPEN,
    OFFICE_SUMMER_COOLED,
    OFFICE_SUMMER_HOT,
    OFFICE_TRANSITION,
    *EMPTY_ALL_SEASONS,
]

# --- Classroom components -----------------------------------------------------
#                                                                 outdoor    temp        RH        CO2          PM2.5
CLASS_WINTER = component(
    "winter_class_comfortable", "winter", 0.28, True, OCCUPIED_WINTER, (2, 4), (23.5, 0.7), (36, 4), (850, 120), (12, 4))
CLASS_WINTER_STUFFY = component(
    "winter_class_stuffy", "winter", 0.08, False, OCCUPIED_WINTER, (1, 4),   (26.5, 0.7), (42, 5), (1700, 200), (18, 5))
CLASS_SUMMER = component(
    "summer_class_cooled", "summer", 0.22, True, OCCUPIED,        (30, 3),   (25.0, 0.6), (48, 5), (800, 120),  (10, 3))
CLASS_SUMMER_STUFFY = component(
    "summer_class_hot_stuffy", "summer", 0.07, False, OCCUPIED,   (33, 2.5), (29.0, 0.8), (55, 5), (1400, 200), (12, 3))
CLASS_TRANSITION = component(
    "transition_class", "transition", 0.20, True, OCCUPIED,       (15, 4),   (24.0, 0.7), (44, 5), (750, 100),  (10, 3))

CLASSROOM = [
    CLASS_WINTER,
    CLASS_WINTER_STUFFY,
    CLASS_SUMMER,
    CLASS_SUMMER_STUFFY,
    CLASS_TRANSITION,
    SMOG_EPISODE,
    *EMPTY_ALL_SEASONS,
]

# --- Rooms --------------------------------------------------------------------
# The per-room differences below are assumptions that make the rooms differ;
# change them freely.
ROOMS = {
    # Larger AC (3.5 kW), well managed: mostly comfortable, window rarely open.
    "head-office": [
        tweak(OFFICE_WINTER_HEATED, weight=0.35),
        tweak(OFFICE_WINTER_OVERHEATED, weight=0.05),
        tweak(OFFICE_SUMMER_COOLED, weight=0.30),
        tweak(OFFICE_SUMMER_HOT, weight=0.05),
        OFFICE_TRANSITION,
        *EMPTY_ALL_SEASONS,
    ],
    "office-1": OFFICE,
    # Occupant likes it warm.
    "office-2": [
        tweak(OFFICE_WINTER_HEATED, temperature_c=24.5),
        *OFFICE[1:],
    ],
    # Window often open, so outdoor smog gets in.
    "office-3": [
        *OFFICE[:2],
        tweak(OFFICE_WINDOW_OPEN, weight=0.10),
        *OFFICE[3:],
        SMOG_EPISODE,
    ],
    # Hot in summer afternoons: AC cannot keep up more often.
    "office-4": [
        *OFFICE[:3],
        tweak(OFFICE_SUMMER_COOLED, weight=0.17),
        tweak(OFFICE_SUMMER_HOT, weight=0.15),
        OFFICE_TRANSITION,
        *EMPTY_ALL_SEASONS,
    ],
    # Occupant keeps it cool.
    "office-5": [
        tweak(OFFICE_WINTER_HEATED, temperature_c=23.0),
        *OFFICE[1:],
    ],
    # End of the corridor: colder in winter.
    "office-6": [
        tweak(OFFICE_WINTER_HEATED, temperature_c=23.2, outdoor_temperature_c=0),
        *OFFICE[1:],
    ],
    "classroom-1": CLASSROOM,
    # More students: more CO2 and stuffy hours more often.
    "classroom-2": [
        tweak(CLASS_WINTER, co2_ppm=950),
        tweak(CLASS_WINTER_STUFFY, weight=0.12),
        tweak(CLASS_SUMMER, co2_ppm=900),
        *CLASSROOM[3:],
    ],
}
