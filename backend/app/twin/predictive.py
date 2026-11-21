"""The forecasts of Predictive control (SDD Table 5; URD Annex A, use cases VI and IX).

Predictive control is Rule-based control plus acting in advance:

- pre-conditioning at the latest suitable time (use case VI): the time the air
  conditioner of a Room needs to reach its Setpoint is learned from the warm-ups
  (or cool-downs) EcoTwin has seen in that Room during the run;
- the expected arrival in a Faculty Office, from the Card Read Events of its
  professor (UR-OC-05): the usual time of earlier days and today's Card Read Event;
- the carbon dioxide trend, to start ventilation before 900 ppm (use case IX).

This is EcoTwin's own model, fitted to the floor data. It never reads the
Simulator's parameters or the Ground-Truth Headcount (SDD 3.1).
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from statistics import median

STEP = timedelta(seconds=60)
FIXED_LEAD = timedelta(minutes=30)      # before any warm-up was seen (use case VI, 2B; as UR-CT-03)
LEAD_MARGIN = timedelta(minutes=5)
MAX_LEAD = timedelta(minutes=120)
REACHED_C = 0.3          # a warm-up ends when the air is this close to the Setpoint
MIN_GAP_C = 1.0          # a warm-up that starts closer to the Setpoint is too short to learn from
MAX_WARMUP = timedelta(minutes=120)
KEEP_WARMUPS = 5         # the latest warm-ups of each Room and direction
CO2_TREND_WINDOW = timedelta(minutes=10)
CO2_TREND_MIN_SAMPLES = 5


@dataclass(frozen=True)
class _Warmup:
    started_at: datetime
    start_c: float
    setpoint_c: float

    @property
    def heating(self) -> bool:
        return self.setpoint_c > self.start_c


class WarmupLearner:
    """Minutes per degree the air conditioner of each Room needs to bring the air to its
    Setpoint ("the learned time to setpoint", use case VI), heating and cooling apart.

    A warm-up starts when the air conditioner is switched On at least 1 C away from its
    Setpoint and ends when the air is within 0.3 C of it. It is dropped if the air
    conditioner goes to Standby, the Setpoint changes, a window opens or the temperature
    Sensor falls silent first (UR-DA-07): its end would only be seen when the Sensor
    reports again, and the warm-up would look much slower than it was.
    """

    def __init__(self) -> None:
        self._open: dict[str, _Warmup] = {}
        self._rates: dict[tuple[str, bool], deque[float]] = {}
        self._was_on: dict[str, bool] = {}
        self._last_c: dict[str, float] = {}

    def observe(self, room_id: str, ac_on: bool, setpoint_c: float | None, air_c: float | None,
                window_open: bool, now: datetime) -> None:
        was_on = self._was_on.get(room_id, ac_on)
        before = self._last_c.get(room_id, air_c)
        self._was_on[room_id] = ac_on
        if air_c is not None:
            self._last_c[room_id] = air_c
        w = self._open.get(room_id)
        if w is not None:
            if not ac_on or window_open or setpoint_c is None or air_c is None \
                    or abs(setpoint_c - w.setpoint_c) > 0.05 or now - w.started_at > MAX_WARMUP:
                del self._open[room_id]
            elif air_c is not None and (w.setpoint_c - air_c) * (1 if w.heating else -1) <= REACHED_C:
                minutes = (now - w.started_at) / timedelta(minutes=1)
                rate = minutes / (abs(w.setpoint_c - w.start_c) - REACHED_C)
                self._rates.setdefault((room_id, w.heating), deque(maxlen=KEEP_WARMUPS)).append(rate)
                del self._open[room_id]
            return
        if ac_on and not was_on and not window_open and setpoint_c is not None and before is not None \
                and abs(setpoint_c - before) >= MIN_GAP_C:
            # Switched On at the start of the step this report closes, from the air of the step before.
            self._open[room_id] = _Warmup(now - STEP, before, setpoint_c)

    def minutes_per_degree(self, room_id: str, heating: bool) -> float | None:
        rates = self._rates.get((room_id, heating))
        return median(rates) if rates else None

    def lead_time(self, room_id: str, air_c: float | None, setpoint_c: float) -> timedelta | None:
        """How long before it is needed the air conditioner must start; None when the air is
        already at the Setpoint (use case VI, 4B: no Command)."""
        if air_c is None:
            return FIXED_LEAD
        gap = setpoint_c - air_c
        if abs(gap) <= REACHED_C:
            return None
        rate = self.minutes_per_degree(room_id, gap > 0)
        if rate is None:
            return FIXED_LEAD
        lead = timedelta(minutes=math.ceil(rate * (abs(gap) - REACHED_C))) + LEAD_MARGIN
        return min(lead, MAX_LEAD)


def _day(at: datetime) -> date:
    return at.date()      # simulated times carry the floor's +03:00 offset


class ArrivalPattern:
    """When the professor of each Faculty Office arrives, from the Card Read Events
    attributed to that office (UR-OC-05). The usual arrival is the median time of the
    first Card Read Event of earlier days of the same kind (working day or weekend);
    use case VI, 2B: "the pattern of earlier days"."""

    def __init__(self) -> None:
        self._first: dict[str, dict[date, datetime]] = {}
        self._last: dict[str, datetime] = {}

    def card_read(self, room_id: str, at: datetime) -> None:
        self._first.setdefault(room_id, {}).setdefault(_day(at), at)
        if room_id not in self._last or at > self._last[room_id]:
            self._last[room_id] = at

    def read_today(self, room_id: str, now: datetime) -> datetime | None:
        """The latest Card Read Event of the office today, if any."""
        last = self._last.get(room_id)
        return last if last is not None and _day(last) == _day(now) and last <= now else None

    def usual(self, room_id: str, now: datetime) -> datetime | None:
        today = _day(now)
        weekend = today.weekday() >= 5
        times = [at for day, at in self._first.get(room_id, {}).items()
                 if day < today and (day.weekday() >= 5) == weekend]
        if not times:
            return None
        local = [at.astimezone(now.tzinfo) for at in times]
        minutes = median(at.hour * 60 + at.minute for at in local)
        midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
        return midnight + timedelta(minutes=round(minutes))


def co2_forecast(samples: list[tuple[datetime, float]], now: datetime, ahead: timedelta) -> float | None:
    """The carbon dioxide concentration ``ahead`` of ``now`` on the least-squares line through
    the readings of the last 10 min; None with fewer than 5 readings."""
    recent = [(at, v) for at, v in samples if now - CO2_TREND_WINDOW < at <= now]
    if len(recent) < CO2_TREND_MIN_SAMPLES:
        return None
    xs = [(at - now) / timedelta(minutes=1) for at, _ in recent]
    ys = [v for _, v in recent]
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    sxx = sum((x - mx) ** 2 for x in xs)
    if sxx == 0:
        return None
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx
    return my + slope * (ahead / timedelta(minutes=1) - mx)
