"""ControlManager and CommandDispatcher (SDD 2.4 "control decision cycle", 3.1, 3.4, 5.3).

Every complete step the ControlManager forms the wanted state of every
Actuator from the control mode and the URD rules, then applies the checks of
SDD 2.4 in their fixed order:

1. an active override keeps the Occupant's setting (UR-RC-03/04);
2. a Setpoint is limited to the Setpoint Range 18-26 C (UR-CT-08);
3. an air conditioner's Operating State changes at least 10 min apart
   (UR-CN-06, which takes precedence over every other rule).

A Command is formed only where the wanted state differs from what the
Actuator reports (or what a pending Command will set). Each carries a
Recommendation: a reason code for translation (UR-CN-08) and an English text.

Rules (URD v4), in Rule-based and Predictive control:
- AC: On with a Setpoint inside the Comfort Band while the Room is Occupied
  (UR-CT-01) or a class starts within 30 min (UR-CT-03); Standby otherwise
  (UR-CT-02). Window open while On for 300 s -> Standby (UR-WN-03); it is not
  switched On again while the window stays open; when the window closes in an
  Occupied Room it is switched On (UR-WN-04).
- Ventilation: On when CO2 > 900 ppm in an Occupied Room (UR-CT-04); Standby
  after 10 min below 700 ppm (UR-CT-05) or when the Room is Unoccupied (UR-CT-02).
- Air purifier: On when PM2.5 > 15 ug/m3 in an Occupied Room (UR-CT-06);
  Standby after 10 min below 10 ug/m3 (UR-CT-07) or when Unoccupied (UR-CT-02).
Manual baseline (Table 5): weekdays 08:00-18:00 every Actuator On, AC at 22 C.
Predictive control (Table 5) = the rules above, plus acting in advance (app.twin.predictive;
docs/contracts/control-interpretations.md, items 10-13):
- AC: switched On at the latest suitable time before a class, from the learned time to the
  Setpoint (use case VI), instead of a fixed 30 min, so that the air is at the Setpoint 10 min
  before the class, when the students come in; in a Faculty Office before the usual arrival of
  its professor and from the professor's Card Read Event until the office is Occupied;
- ventilation: On when the CO2 trend reaches 900 ppm within 10 min (use case IX);
- air purifier: already On above 10 ug/m3 in an Occupied Room, because of the sensor's accuracy.
"""

from __future__ import annotations

import logging
import math
import uuid
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from app.twin import messages, predictive
from app.twin.ingest import ActuatorStatus, RoomState

log = logging.getLogger(__name__)

SETPOINT_RANGE_C = (18.0, 26.0)                  # UR-CT-08
AC_MIN_GAP = timedelta(minutes=10)              # UR-CN-06
PRECONDITION = timedelta(minutes=30)            # UR-CT-03
WINDOW_AC_OFF_AFTER = timedelta(seconds=300)    # UR-WN-03
CO2_VENT_ON_PPM, CO2_VENT_OFF_PPM = 900.0, 700.0        # UR-CT-04, UR-CT-05
PM25_PURIFIER_ON, PM25_PURIFIER_OFF = 15.0, 10.0        # UR-CT-06, UR-CT-07
# The PM sensor (SPS30, SDD Table 11) reads within +-10 ug/m3, so a reading of 10-15 can hide a true
# value above the 15 ug/m3 that UR-PF-04 judges. In Predictive control the purifier of an Occupied
# Room therefore starts at 10 (docs/contracts/control-interpretations.md, item 11).
PM25_PURIFIER_EARLY = 10.0
ARRIVAL_HOLD = timedelta(minutes=60)       # Predictive: how long a professor's Card Read keeps the AC On
USUAL_ARRIVAL_GRACE = timedelta(minutes=20)  # Predictive: pre-conditioning for the usual arrival ends this late
CLASS_EARLY = timedelta(minutes=10)        # Predictive: students come in before the Class Start Time
CO2_FORECAST_AHEAD = timedelta(minutes=10)  # Predictive: the CO2 trend horizon (use case IX)
LOW_HOLD = timedelta(minutes=10)                        # UR-CT-05, UR-CT-07
MANUAL_HOURS = (8, 18)                                  # Manual baseline, SDD Table 5
MANUAL_SETPOINT_C = 22.0
NO_ESTIMATE_OFFICE_CO2_PPM = 700.0    # occupancy fallback before the first estimate (see occupied())
FALLBACK_EMPTY_AFTER = timedelta(minutes=15)   # UR-OC-03: Unoccupied only after 15 min without people
SILENT_HOLD = timedelta(minutes=120)  # a silent CO2 Sensor keeps the fallback Occupancy State this long
MAX_SENDS = 5          # a Command still unconfirmed after this many steps is given up
STEP = timedelta(seconds=60)
FRESH_FOR = timedelta(seconds=180)     # older readings mean a silent Sensor (UR-DA-07), not the present


def fresh(room: RoomState, quantity: str, now: datetime) -> float | None:
    """A Room Quantity only while its Sensor still reports: the last value of a silent
    Sensor must not keep a rule or an Alert condition running."""
    at = room.quantity_at.get(quantity)
    if at is None or now - at > FRESH_FOR:
        return None
    return room.quantities.get(quantity)


@dataclass(frozen=True)
class Decision:
    actuator_id: str
    operating_state: str
    setpoint_c: float | None
    reason: str
    reason_code: str = ""
    source: str = "twin"


@dataclass(frozen=True)
class RoomLimits:
    comfort_min_c: float = 20.0
    comfort_max_c: float = 24.0
    co2_limit_ppm: float = 1000.0
    pm25_limit_ugm3: float = 15.0


@dataclass(frozen=True)
class ControlSettings:
    control_mode: str = "rule_based"         # manual, rule_based, predictive (UR-CT-09)
    override_minutes: int = 60
    rooms: dict[str, RoomLimits] = field(default_factory=dict)

    def limits(self, room_id: str) -> RoomLimits:
        return self.rooms.get(room_id, RoomLimits())


@dataclass(frozen=True)
class Override:
    actuator_id: str
    operating_state: str | None
    setpoint_c: float | None
    ends_at: datetime


@dataclass
class ControlInputs:
    """What a control cycle reads besides the floor data (from the TwinStateManager)."""

    settings: ControlSettings = field(default_factory=ControlSettings)
    timetable: list[tuple[str, datetime, datetime]] = field(default_factory=list)   # room, start, end
    weather: list[tuple[datetime, float]] = field(default_factory=list)   # time, outdoor C (IF-07; not used by the rules)
    overrides: dict[str, Override] = field(default_factory=dict)
    offices: dict[str, str] = field(default_factory=dict)      # pseudonym -> office (IF-07 office_assignment)
    enrolments: dict[tuple[str, datetime], int] = field(default_factory=dict)       # (room, start) -> Enrolment
    attendance_rate: float = 0.8              # IF-07; Expected Headcount = round(Enrolment x rate)

    def in_class(self, room_id: str, now: datetime) -> bool:
        return any(r == room_id and start <= now < end for r, start, end in self.timetable)

    def class_soon(self, room_id: str, now: datetime) -> bool:
        return any(r == room_id and now <= start <= now + PRECONDITION for r, start, _ in self.timetable)

    def expected_headcount(self, room_id: str, start: datetime) -> int:
        """URD: the Enrolment of the class times the Attendance Rate, rounded to the nearest person."""
        return int(math.floor(self.enrolments.get((room_id, start), 0) * self.attendance_rate + 0.5))

    def next_class(self, room_id: str, now: datetime, within: timedelta) -> datetime | None:
        starts = [start for r, start, _ in self.timetable if r == room_id and now <= start <= now + within]
        return min(starts) if starts else None


class ControlManager:
    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self._low_co2_since: dict[str, datetime] = {}
        self._low_pm_since: dict[str, datetime] = {}
        self._open_with_ac_since: dict[str, datetime] = {}
        self._ac_state: dict[str, str] = {}
        self._ac_changed_at: dict[str, datetime] = {}
        self._window_since_seen: dict[str, Any] = {}   # window_changed_at the window timer started from
        self.held: dict[str, datetime] = {}      # AC actuator -> when its wanted change becomes allowed
        self._intended: dict[str, bool] = {}     # Actuator -> EcoTwin itself wants it On (see intends_on)
        # Predictive control
        self.warmups = predictive.WarmupLearner()
        self.arrivals = predictive.ArrivalPattern()
        self._co2: dict[str, deque[tuple[datetime, float]]] = {}
        self._occupied_at: dict[str, datetime] = {}
        self._fallback: dict[str, tuple[bool, datetime]] = {}    # room -> CO2 fallback state, when last read
        self._fallback_low_since: dict[str, datetime] = {}       # room -> CO2 below the threshold since
        self._latch: dict[str, tuple[datetime, datetime, str, str]] = {}   # room -> until, since, code, reason

    def restore(self, ac_changes: dict[str, tuple[str, datetime]]) -> None:
        """AC Operating State and the time of its last change, read back after a restart."""
        for actuator_id, (state, changed_at) in ac_changes.items():
            self._ac_state[actuator_id] = state
            if changed_at is not None:
                self._ac_changed_at[actuator_id] = changed_at

    def card_reads(self, events: list[dict[str, Any]], inputs: ControlInputs) -> None:
        """The Card Read Events of a step. A professor's is attributed to his or her Faculty
        Office (UR-OC-05); Predictive control learns the usual arrival from them."""
        for event in events:
            room_id = inputs.offices.get(event.get("pseudonym") or "")
            if event.get("role") == "professor" and room_id:
                self.arrivals.card_read(room_id, event["simulated_at"])

    # ---------------------------------------------------------------- helpers

    def occupied(self, room_id: str, room: RoomState, occupancy: dict[str, str],
                 inputs: ControlInputs, now: datetime) -> bool:
        """The Occupancy State of the OccupancyEstimator. Before its first estimate (the
        first 30 min of a run, or without the model) a Classroom counts as Occupied
        while a class is in session and any other Room while its CO2 is above 700 ppm;
        an Occupied Room becomes Unoccupied only after 15 min below that (UR-OC-03), as
        the estimator does after 15 min at a Headcount of 0.
        While that CO2 Sensor is silent (a dropout, UR-DA-07) the Room keeps the state of
        its last reading for up to 2 h: no data is not taken as an empty Room."""
        if room_id in occupancy:
            return occupancy[room_id] == "occupied"
        if room_id.startswith("classroom"):
            return inputs.in_class(room_id, now)
        co2 = fresh(room, "co2_ppm", now)
        if co2 is not None:
            if co2 > NO_ESTIMATE_OFFICE_CO2_PPM:
                self._fallback_low_since.pop(room_id, None)
                state = True
            else:
                low_since = self._fallback_low_since.setdefault(room_id, now)
                last = self._fallback.get(room_id)
                was_occupied = last is not None and last[0]
                state = was_occupied and now - low_since < FALLBACK_EMPTY_AFTER
            self._fallback[room_id] = (state, now)
            return state
        last = self._fallback.get(room_id)
        return last is not None and last[0] and now - last[1] <= SILENT_HOLD

    @staticmethod
    def comfort_setpoint(limits: RoomLimits) -> float:
        """The middle of the Comfort Band (22 C for 20-24 C), in every season. The Manual
        Behaviour Model holds a fixed 22 C, so a saving of Rule-based or Predictive control
        comes from when the devices run, not from a lower Setpoint
        (docs/contracts/control-interpretations.md, item 1)."""
        return round((limits.comfort_min_c + limits.comfort_max_c) / 2, 1)

    def _track(self, room_id: str, room: RoomState, actuators: dict[str, ActuatorStatus], now: datetime) -> None:
        co2, pm = fresh(room, "co2_ppm", now), fresh(room, "pm25_ugm3", now)
        for value, low, since in ((co2, CO2_VENT_OFF_PPM, self._low_co2_since),
                                  (pm, PM25_PURIFIER_OFF, self._low_pm_since)):
            if value is not None and value < low:
                since.setdefault(room_id, now)
            else:
                since.pop(room_id, None)
        co2_at = room.quantity_at.get("co2_ppm")
        if co2 is not None and co2_at is not None:
            samples = self._co2.setdefault(room_id, deque(maxlen=12))
            if not samples or samples[-1][0] != co2_at:
                samples.append((co2_at, co2))
        ac_id = f"{room_id}.ac"
        ac = actuators.get(ac_id)
        if ac is not None:
            self.warmups.observe(room_id, ac.operating_state == "on", ac.setpoint_c,
                                 fresh(room, "temperature_c", now), room.window_state == "open", now)
            previous = self._ac_state.get(ac_id)
            if previous is not None and previous != ac.operating_state:
                # The simulator applies a Command at the start of the step this report closes,
                # so the change happened one step ago (UR-CN-06 counts from the real change).
                self._ac_changed_at[ac_id] = now - STEP
            self._ac_state[ac_id] = ac.operating_state
            if room.window_state == "open" and ac.operating_state == "on":
                start = room.window_changed_at or now
                if self._window_since_seen.get(room_id) != room.window_changed_at:
                    self._open_with_ac_since.pop(room_id, None)       # the window opened again
                    self._window_since_seen[room_id] = room.window_changed_at
                ac_since = self._ac_changed_at.get(ac_id)
                self._open_with_ac_since.setdefault(room_id, max(start, ac_since) if ac_since else start)
            else:
                self._open_with_ac_since.pop(room_id, None)

    def window_open_with_ac_for(self, room_id: str, now: datetime) -> timedelta:
        since = self._open_with_ac_since.get(room_id)
        return now - since if since is not None else timedelta(0)

    # ---------------------------------------------------------------- the cycle

    def decide(self, rooms: dict[str, RoomState], actuators: dict[str, ActuatorStatus],
               occupancy: dict[str, str], now: datetime, inputs: ControlInputs | None = None,
               pending: dict[str, Any] | None = None) -> list[Decision]:
        inputs = inputs or ControlInputs()
        pending = pending or {}
        mode = inputs.settings.control_mode
        wanted: list[Decision] = []
        for room_id, room in sorted(rooms.items()):
            self._track(room_id, room, actuators, now)
            if mode == "manual":
                wanted += self._manual(room_id, actuators, now)
            else:
                wanted += self._rules(room_id, room, actuators, occupancy, inputs, now)
        # An active override holds its Actuator even where no rule wants a change (UR-RC-03).
        covered = {d.actuator_id for d in wanted}
        for actuator_id, o in inputs.overrides.items():
            if actuator_id in actuators and actuator_id not in covered and o.ends_at > now:
                wanted.append(Decision(actuator_id, o.operating_state or actuators[actuator_id].operating_state,
                                       o.setpoint_c, "Occupant override", "override", "override"))
        decisions = []
        for d in wanted:
            d = self._checks(d, inputs, now)
            if d is None:
                continue
            self._intended[d.actuator_id] = d.operating_state == "on" and d.source != "override"
            current = actuators.get(d.actuator_id)
            target = pending.get(d.actuator_id)
            effective = ((target.operating_state, target.setpoint_c) if target is not None
                         else (current.operating_state, current.setpoint_c) if current is not None else None)
            if effective is None:
                continue
            same_state = effective[0] == d.operating_state
            same_setpoint = d.setpoint_c is None or effective[1] == d.setpoint_c
            if same_state and same_setpoint:
                continue
            if not same_state and d.actuator_id.endswith(".ac"):
                if not self._ac_change_allowed(d.actuator_id, now):
                    continue
            decisions.append(d)
        return decisions

    def _manual(self, room_id: str, actuators: dict[str, ActuatorStatus], now: datetime) -> list[Decision]:
        working = now.weekday() < 5 and MANUAL_HOURS[0] <= (now - timedelta(seconds=1)).hour < MANUAL_HOURS[1]
        state = "on" if working else "standby"
        out = []
        for kind in ("ac", "vent", "purifier"):
            actuator_id = f"{room_id}.{kind}"
            if actuator_id in actuators:
                out.append(Decision(actuator_id, state, MANUAL_SETPOINT_C if kind == "ac" else None,
                                    f"Manual baseline: {'working hours' if working else 'outside working hours'}",
                                    "manual_schedule_on" if working else "manual_schedule_off"))
        return out

    def _rules(self, room_id: str, room: RoomState, actuators: dict[str, ActuatorStatus],
               occupancy: dict[str, str], inputs: ControlInputs,
               now: datetime) -> list[Decision]:
        out = []
        occupied = self.occupied(room_id, room, occupancy, inputs, now)
        if occupied:
            self._occupied_at[room_id] = now
        predictive_mode = inputs.settings.control_mode == "predictive"
        limits = inputs.settings.limits(room_id)
        co2, pm = fresh(room, "co2_ppm", now), fresh(room, "pm25_ugm3", now)

        ac_id = f"{room_id}.ac"
        ac = actuators.get(ac_id)
        if ac is not None:
            soon = room_id.startswith("classroom") and inputs.class_soon(room_id, now)
            air = fresh(room, "temperature_c", now)
            setpoint = self.comfort_setpoint(limits)
            window_open = room.window_state == "open"
            if window_open and ac.operating_state == "on" and \
                    self.window_open_with_ac_for(room_id, now) >= WINDOW_AC_OFF_AFTER:
                out.append(Decision(ac_id, "standby", None, "Window open for 5 min with the air conditioner on",
                                    "window_open_ac_off"))
            elif window_open and ac.operating_state != "on":
                pass    # not switched on while the window is open; UR-WN-04 switches it on when it closes
            elif occupied:
                out.append(Decision(ac_id, "on", setpoint, f"Room occupied: keep {setpoint:.1f} C in the comfort band",
                                    "occupied_comfort"))
            elif predictive_mode and (ahead := self._precondition(room_id, inputs, setpoint, air, now)):
                out.append(Decision(ac_id, "on", setpoint, ahead[1], ahead[0]))
            elif soon and not predictive_mode:
                out.append(Decision(ac_id, "on", setpoint, f"Class starts within 30 min: pre-condition to {setpoint:.1f} C",
                                    "class_precondition"))
            elif soon and ac.operating_state != "on" and ac.setpoint_c is not None and \
                    not limits.comfort_min_c <= ac.setpoint_c <= limits.comfort_max_c:
                # UR-CT-03 in Predictive control: the Setpoint is inside the band 30 min ahead,
                # the AC itself starts at the computed time.
                out.append(Decision(ac_id, "standby", setpoint,
                                    f"Class starts within 30 min: Setpoint {setpoint:.1f} C in the comfort band",
                                    "class_setpoint"))
            else:
                out.append(Decision(ac_id, "standby", None, "Room unoccupied", "unoccupied_standby"))

        vent_id = f"{room_id}.vent"
        if vent_id in actuators:
            forecast = (predictive.co2_forecast(list(self._co2.get(room_id, ())), now, CO2_FORECAST_AHEAD)
                        if predictive_mode and co2 is not None and co2 >= CO2_VENT_OFF_PPM else None)
            if not occupied:
                out.append(Decision(vent_id, "standby", None, "Room unoccupied", "unoccupied_standby"))
            elif co2 is not None and co2 > CO2_VENT_ON_PPM:
                out.append(Decision(vent_id, "on", None, f"CO2 {co2:.0f} ppm above 900 ppm in an occupied room",
                                    "co2_high"))
            elif forecast is not None and forecast > CO2_VENT_ON_PPM:
                out.append(Decision(vent_id, "on", None,
                                    f"CO2 forecast {forecast:.0f} ppm in 10 min (now {co2:.0f} ppm)", "co2_forecast"))
            elif room_id in self._low_co2_since and now - self._low_co2_since[room_id] >= LOW_HOLD:
                out.append(Decision(vent_id, "standby", None, "CO2 below 700 ppm for 10 min", "co2_low"))

        purifier_id = f"{room_id}.purifier"
        if purifier_id in actuators:
            if not occupied:
                out.append(Decision(purifier_id, "standby", None, "Room unoccupied", "unoccupied_standby"))
            elif pm is not None and pm > PM25_PURIFIER_ON:
                out.append(Decision(purifier_id, "on", None,
                                    f"PM2.5 {pm:.1f} ug/m3 above 15 ug/m3 in an occupied room", "pm25_high"))
            elif predictive_mode and pm is not None and pm > PM25_PURIFIER_EARLY:
                out.append(Decision(purifier_id, "on", None,
                                    f"PM2.5 {pm:.1f} ug/m3 near the 15 ug/m3 limit (sensor accuracy +-10)",
                                    "pm25_near_limit"))
            elif room_id in self._low_pm_since and now - self._low_pm_since[room_id] >= LOW_HOLD:
                out.append(Decision(purifier_id, "standby", None, "PM2.5 below 10 ug/m3 for 10 min", "pm25_low"))
        return out

    def _precondition(self, room_id: str, inputs: ControlInputs, setpoint: float, air: float | None,
                      now: datetime) -> tuple[str, str] | None:
        """Predictive control: (reason code, reason) for switching the AC of an Unoccupied Room On
        ahead of its use, or None. Once started, pre-conditioning lasts until the class starts or
        the office is Occupied, so the shrinking lead time cannot switch it off again."""
        latch = self._latch.get(room_id)
        if latch is not None:
            until, since, code, reason = latch
            occupied_since = self._occupied_at.get(room_id)
            card = self.arrivals.read_today(room_id, now)
            ended = (now > until or (occupied_since is not None and occupied_since >= since)
                     or (code == "arrival_precondition" and card is not None and card >= since))
            if not ended:
                return code, reason
            del self._latch[room_id]

        if room_id.startswith("classroom"):
            # The air should be at the Setpoint when the students come in, 10 min before the class.
            start = inputs.next_class(room_id, now, predictive.MAX_LEAD + CLASS_EARLY)
            lead = self.warmups.lead_time(room_id, air, setpoint) if start is not None else None
            if start is None or lead is None or now < start - CLASS_EARLY - lead:
                return None
            # Times are written on the floor's clock (the Timetable comes back from the tables in UTC).
            local = start.astimezone(now.tzinfo)
            reason = (f"Class at {local:%H:%M}: AC on {self._lead_text(room_id, air, setpoint, lead)} "
                      f"to reach {setpoint:.1f} C by {local - CLASS_EARLY:%H:%M}")
            self._latch[room_id] = (start, now, "predictive_precondition", reason)
            return "predictive_precondition", reason

        card = self.arrivals.read_today(room_id, now)
        if card is not None:
            occupied_since = self._occupied_at.get(room_id)
            if now < card + ARRIVAL_HOLD and (occupied_since is None or occupied_since < card):
                return "card_arrival", (f"Professor's card read at {card.astimezone(now.tzinfo):%H:%M}: "
                                        "AC on before the office is occupied")
            return None
        usual = self.arrivals.usual(room_id, now)
        lead = self.warmups.lead_time(room_id, air, setpoint) if usual is not None else None
        if usual is None or lead is None or not usual - lead <= now < usual + USUAL_ARRIVAL_GRACE:
            return None
        reason = (f"Usual arrival at {usual:%H:%M}: AC on {self._lead_text(room_id, air, setpoint, lead)} "
                  f"to reach {setpoint:.1f} C")
        # Not coming by 20 min after the usual time: Standby; a Card Read Event switches it on again.
        self._latch[room_id] = (usual + USUAL_ARRIVAL_GRACE, now, "arrival_precondition", reason)
        return "arrival_precondition", reason

    def _lead_text(self, room_id: str, air: float | None, setpoint: float, lead: timedelta) -> str:
        minutes = int(lead / timedelta(minutes=1))
        learned = air is not None and self.warmups.minutes_per_degree(room_id, setpoint > air) is not None
        return f"{minutes} min ahead" + ("" if learned else " (fixed lead, no warm-up seen yet)")

    def _checks(self, d: Decision, inputs: ControlInputs, now: datetime) -> Decision | None:
        """Override first, then the Setpoint Range (SDD 2.4). The 10 min rule is applied in decide()."""
        override = inputs.overrides.get(d.actuator_id)
        if override is not None and override.ends_at > now:
            d = Decision(d.actuator_id, override.operating_state or d.operating_state,
                         override.setpoint_c if override.setpoint_c is not None else d.setpoint_c,
                         "Occupant override", "override", "override")
        if d.setpoint_c is not None:
            low, high = SETPOINT_RANGE_C
            clamped = min(max(d.setpoint_c, low), high)
            if clamped != d.setpoint_c:
                d = Decision(d.actuator_id, d.operating_state, clamped,
                             f"{d.reason} (Setpoint limited to {clamped:.1f} C)", d.reason_code, d.source)
        return d

    def intends_on(self, actuator_id: str) -> bool:
        """Whether the latest control cycle itself wanted the Actuator On: pre-conditioning or the
        Manual baseline schedule, so an Unoccupied Room with it On is no anomaly (UR-PM-07). An
        Occupant override that keeps it On does not count."""
        return self._intended.get(actuator_id, False)

    def hold_until(self, actuator_id: str, now: datetime) -> datetime | None:
        """When the 10 min rule (UR-CN-06) next allows the AC's Operating State to change; None if now."""
        last = self._ac_changed_at.get(actuator_id)
        if last is None or now - last >= AC_MIN_GAP:
            return None
        return last + AC_MIN_GAP

    def _ac_change_allowed(self, actuator_id: str, now: datetime) -> bool:
        """UR-CN-06: 10 min since the last change of the AC's Operating State."""
        last = self._ac_changed_at.get(actuator_id)
        if last is None or now - last >= AC_MIN_GAP:
            self.held.pop(actuator_id, None)
            return True
        self.held[actuator_id] = last + AC_MIN_GAP
        return False


@dataclass
class Pending:
    command_id: str
    actuator_id: str
    operating_state: str
    setpoint_c: float | None
    source: str
    reason: str
    reason_code: str = ""
    sends: int = 0


class CommandDispatcher:
    """Sends the Command set of a step and follows each Command until IF-02 confirms it."""

    def __init__(self) -> None:
        self.pending: dict[str, Pending] = {}
        self._counter = 0
        self._session = uuid.uuid4().hex[:6]

    def reset(self) -> None:
        """Start a run. The message ids get a new session part, so that after a backend
        restart in the middle of a run they never repeat ids the simulator has seen
        (it drops a repeated (run_id, message_id) as a QoS 1 duplicate)."""
        self.pending.clear()
        self._counter = 0
        self._session = uuid.uuid4().hex[:6]

    def forget(self, command_ids: list[str]) -> None:
        self.pending = {a: p for a, p in self.pending.items() if p.command_id not in command_ids}

    def confirm(self, actuators: dict[str, ActuatorStatus]) -> list[str]:
        """Command ids that the latest IF-02 reports as applied; they stop being pending."""
        done = [p.command_id for a, p in self.pending.items()
                if a in actuators and actuators[a].last_command_id == p.command_id]
        self.pending = {a: p for a, p in self.pending.items() if p.command_id not in done}
        return done

    def close_step(self, run_id: str, step: int, issued_at: datetime,
                   decisions: list[Decision]) -> tuple[list[tuple[str, dict]], list[dict[str, Any]]]:
        """(topic, body) of every Command of step k and the rows of the new ones.

        A new decision for an Actuator replaces its pending Command; an
        unconfirmed Command is sent again with the same command_id (SDD 5.3).
        """
        new_rows = []
        for d in decisions:
            current = self.pending.get(d.actuator_id)
            if current and (current.operating_state, current.setpoint_c) == (d.operating_state, d.setpoint_c):
                continue
            command_id = str(uuid.uuid4())
            self.pending[d.actuator_id] = Pending(command_id, d.actuator_id, d.operating_state, d.setpoint_c,
                                                  d.source, d.reason, d.reason_code)
            new_rows.append(self.pending[d.actuator_id])
        out = []
        for actuator_id, p in list(self.pending.items()):
            if p.sends >= MAX_SENDS:
                log.warning("Command %s for %s never confirmed; given up", p.command_id, actuator_id)
                del self.pending[actuator_id]
                continue
            p.sends += 1
            self._counter += 1
            message_id = f"c-{self._session}-{self._counter:07d}"
            out.append((messages.command_topic(run_id, actuator_id),
                        messages.command(run_id, message_id, p.command_id, step, actuator_id, p.operating_state,
                                         p.setpoint_c, p.source, issued_at)))
        rows = []
        for p in new_rows:
            body = next(b for _, b in out if b["command_id"] == p.command_id)
            rows.append({"id": p.command_id, "run_id": run_id, "message_id": body["message_id"], "step": step,
                         "actuator_id": p.actuator_id, "state": p.operating_state, "setpoint_c": p.setpoint_c,
                         "source": p.source, "reason": p.reason, "reason_code": p.reason_code,
                         "published_at": issued_at})
        return out, rows
