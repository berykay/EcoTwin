"""Predictive control (SDD Table 5; URD use cases VI and IX) and its forecasts."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.twin import predictive
from app.twin.control import ControlInputs, ControlManager, ControlSettings
from app.twin.ingest import ActuatorStatus, RoomState

T = datetime.fromisoformat("2026-11-09T09:00:00+03:00")    # a Monday
MIN = timedelta(minutes=1)
DAY = timedelta(days=1)
FUTURE = T + timedelta(days=365)
WEATHER = [(T - timedelta(hours=1), 6.0)]                  # heating season; the Setpoint is 22 C all year


def room(co2=600.0, pm=5.0, temp=21.0, read_at=FUTURE):
    q = {"co2_ppm": co2, "pm25_ugm3": pm, "temperature_c": temp}
    return RoomState(quantities=q, quantity_at={k: read_at for k in q}, window_state="closed")


def devices(ac="standby", vent="standby", purifier="standby", setpoint=22.0, room_id="classroom-1"):
    out = {f"{room_id}.ac": ActuatorStatus(ac, setpoint, None),
           f"{room_id}.purifier": ActuatorStatus(purifier, None, None)}
    if room_id.startswith("classroom"):
        out[f"{room_id}.vent"] = ActuatorStatus(vent, None, None)
    return out


def wanted(decisions):
    return {d.actuator_id.rsplit(".", 1)[1]: (d.operating_state, d.setpoint_c, d.reason_code) for d in decisions}


def inputs(mode="predictive", timetable=(), offices=None):
    return ControlInputs(settings=ControlSettings(control_mode=mode), timetable=list(timetable),
                         weather=WEATHER, offices=offices or {})


def learn(cm, room_id, minutes_per_degree, at=T - DAY):
    """One observed warm-up from 16 C to the 21 C Setpoint at the given pace."""
    cm.warmups.observe(room_id, False, 21.0, 16.0, False, at)
    cm.warmups.observe(room_id, True, 21.0, 16.0, False, at + MIN)       # switched On at `at`
    cm.warmups.observe(room_id, True, 21.0, 20.8, False, at + timedelta(minutes=minutes_per_degree * 4.7))


# ------------------------------------------------------------------ the forecasts


def test_the_time_to_setpoint_is_learned_from_a_warm_up():
    w = predictive.WarmupLearner()
    w.observe("office-1", False, 21.0, 16.0, False, T)
    for k in range(1, 12):              # On from T (reported at T + 1 min); 0.5 C per minute
        w.observe("office-1", True, 21.0, 16.0 + 0.5 * (k - 1), False, T + k * MIN)
    assert w.minutes_per_degree("office-1", True) == pytest.approx(11 / 4.7)
    assert w.minutes_per_degree("office-1", False) is None             # cooling is learned apart
    # 4 C below the Setpoint: ceil(2.34 * 3.7) = 9 min, plus a 5 min margin
    assert w.lead_time("office-1", 17.0, 21.0) == timedelta(minutes=14)


def test_without_a_warm_up_the_lead_is_fixed_and_at_the_setpoint_none():
    w = predictive.WarmupLearner()
    assert w.lead_time("office-1", 17.0, 21.0) == predictive.FIXED_LEAD
    assert w.lead_time("office-1", 20.8, 21.0) is None                 # use case VI, 4B
    assert w.lead_time("office-1", None, 21.0) == predictive.FIXED_LEAD


def test_an_interrupted_warm_up_is_not_learned():
    # air_c None: the temperature Sensor is silent (a dropout); its end would be seen late
    for stop in ({"ac_on": False}, {"window_open": True}, {"setpoint_c": 23.0}, {"air_c": None}):
        w = predictive.WarmupLearner()
        w.observe("office-1", False, 21.0, 16.0, False, T)
        w.observe("office-1", True, 21.0, 16.0, False, T + MIN)
        args = {"ac_on": True, "setpoint_c": 21.0, "window_open": False, "air_c": 18.0, **stop}
        w.observe("office-1", args["ac_on"], args["setpoint_c"], args["air_c"], args["window_open"], T + 2 * MIN)
        w.observe("office-1", True, 21.0, 20.9, False, T + 3 * MIN)
        assert w.minutes_per_degree("office-1", True) is None, stop


def test_the_lead_time_is_capped():
    w = predictive.WarmupLearner()
    w.observe("office-1", False, 21.0, 16.0, False, T)
    w.observe("office-1", True, 21.0, 16.0, False, T + MIN)
    w.observe("office-1", True, 21.0, 20.8, False, T + 110 * MIN)       # 23 min per degree
    assert w.lead_time("office-1", 10.0, 21.0) == predictive.MAX_LEAD


def test_the_usual_arrival_is_the_median_of_earlier_days_of_the_same_kind():
    a = predictive.ArrivalPattern()
    for day, clock in ((0, "08:40"), (1, "09:10"), (2, "08:50")):
        h, m = map(int, clock.split(":"))
        a.card_read("office-1", T.replace(hour=h, minute=m) + day * DAY)
        a.card_read("office-1", T.replace(hour=13, minute=5) + day * DAY)    # back from lunch: not the first
    thursday = T + 3 * DAY
    assert a.usual("office-1", thursday.replace(hour=6)) == thursday.replace(hour=8, minute=50)
    assert a.usual("office-1", T.replace(hour=6)) is None                      # nothing before Monday
    assert a.usual("office-1", (T + 5 * DAY).replace(hour=6)) is None          # Saturday: no earlier weekend
    assert a.read_today("office-1", thursday) is None
    assert a.read_today("office-1", (T + 2 * DAY).replace(hour=14)) == (T + 2 * DAY).replace(hour=13, minute=5)


def test_co2_forecast_follows_the_trend_of_the_last_10_min():
    samples = [(T + k * MIN, 600.0 + 40 * k) for k in range(6)]                # 40 ppm per minute
    now = T + 5 * MIN
    assert predictive.co2_forecast(samples, now, 10 * MIN) == pytest.approx(1200.0)
    assert predictive.co2_forecast(samples[-4:], now, 10 * MIN) is None        # fewer than 5 readings
    assert predictive.co2_forecast(samples, now + 20 * MIN, 10 * MIN) is None  # all older than 10 min


# ------------------------------------------------------------------ Classrooms (use case VI)


def test_predictive_starts_the_ac_at_the_latest_suitable_time_and_keeps_it_on():
    cm = ControlManager()
    learn(cm, "classroom-1", 2.0)
    # As read back from the tables: in UTC; the reason is written on the floor's clock
    timetable = [("classroom-1", (T + 30 * MIN).astimezone(timezone.utc), (T + 120 * MIN).astimezone(timezone.utc))]
    vacant = {"classroom-1": "unoccupied"}
    cold = {"classroom-1": room(temp=17.0)}
    # 5 C below 22 C: ceil(2.0 * 4.7) + 5 = 15 min to warm up, done by 09:20 when the students come
    # in (10 min before the class): not yet at 09:04, while Rule-based starts at T (30 min ahead)
    assert "ac" not in wanted(cm.decide(cold, devices(), vacant, T + 4 * MIN, inputs(timetable=timetable)))
    assert wanted(ControlManager().decide(cold, devices(), vacant, T, inputs("rule_based", timetable)))["ac"][2] == \
        "class_precondition"
    d = cm.decide(cold, devices(), vacant, T + 5 * MIN, inputs(timetable=timetable))
    assert wanted(d)["ac"] == ("on", 22.0, "predictive_precondition")
    assert d[0].reason == "Class at 09:30: AC on 15 min ahead to reach 22.0 C by 09:20"
    on = devices("on", setpoint=22.0)
    cm.decide(cold, on, vacant, T + 6 * MIN, inputs(timetable=timetable))     # applied at 09:05
    # Warm already (no lead left), but pre-conditioning holds until the class starts
    warm = {"classroom-1": room(temp=21.9)}
    assert "ac" not in wanted(cm.decide(warm, on, vacant, T + 28 * MIN, inputs(timetable=timetable)))
    assert wanted(cm.decide(warm, on, vacant, T + 31 * MIN, inputs(timetable=timetable)))["ac"] == \
        ("standby", None, "unoccupied_standby")


def test_predictive_without_a_warm_up_uses_the_fixed_lead():
    d = ControlManager().decide({"classroom-1": room(temp=17.0)}, devices(), {"classroom-1": "unoccupied"}, T,
                                inputs(timetable=[("classroom-1", T + 25 * MIN, T + 110 * MIN)]))
    assert wanted(d)["ac"][2] == "predictive_precondition"
    assert "fixed lead" in d[0].reason


def test_a_classroom_already_at_the_setpoint_is_not_preconditioned():
    d = ControlManager().decide({"classroom-1": room(temp=22.0)}, devices(), {"classroom-1": "unoccupied"}, T,
                                inputs(timetable=[("classroom-1", T + 10 * MIN, T + 110 * MIN)]))
    assert "ac" not in wanted(d)                                       # use case VI, 4B


def test_predictive_sets_the_setpoint_into_the_band_30_min_ahead():
    cm = ControlManager()
    learn(cm, "classroom-1", 2.0)
    d = wanted(cm.decide({"classroom-1": room(temp=17.0)}, devices(setpoint=25.0), {"classroom-1": "unoccupied"}, T,
                         inputs(timetable=[("classroom-1", T + 28 * MIN, T + 110 * MIN)])))
    assert d["ac"] == ("standby", 22.0, "class_setpoint")              # UR-CT-03; On follows at 09:03


# ------------------------------------------------------------------ Faculty Offices


def test_a_professors_card_read_switches_the_office_ac_on_until_the_office_is_used():
    cm = ControlManager()
    pin = inputs(offices={"p-1": "office-1"})
    cm.card_reads([{"role": "professor", "pseudonym": "p-1", "simulated_at": T},
                   {"role": "student", "pseudonym": "p-1", "simulated_at": T},
                   {"role": "professor", "pseudonym": "p-unknown", "simulated_at": T}], pin)
    rooms, vacant, occupied = {"office-1": room(co2=450, temp=17.0)}, {"office-1": "unoccupied"}, \
        {"office-1": "occupied"}
    d = cm.decide(rooms, devices(room_id="office-1"), vacant, T + MIN, pin)
    assert wanted(d)["ac"] == ("on", 22.0, "card_arrival")
    assert d[0].reason == "Professor expected in the office: AC on before it is occupied"
    assert "09:0" not in d[0].reason          # the card time never leaves EcoTwin (SDD 5.3)
    on = devices("on", setpoint=22.0, room_id="office-1")
    cm.decide(rooms, on, occupied, T + 20 * MIN, pin)
    # Used and left again: Standby (UR-CT-02), the card read does not hold the AC any more
    assert wanted(cm.decide(rooms, on, vacant, T + 40 * MIN, pin))["ac"] == ("standby", None, "unoccupied_standby")


def test_a_card_read_holds_the_ac_for_60_min_at_most():
    cm = ControlManager()
    pin = inputs(offices={"p-1": "office-1"})
    cm.card_reads([{"role": "professor", "pseudonym": "p-1", "simulated_at": T}], pin)
    rooms, vacant = {"office-1": room(co2=450, temp=17.0)}, {"office-1": "unoccupied"}
    cm.decide(rooms, devices(room_id="office-1"), vacant, T + MIN, pin)
    on = devices("on", setpoint=22.0, room_id="office-1")
    cm.decide(rooms, on, vacant, T + 2 * MIN, pin)                             # applied at 09:01
    assert "ac" not in wanted(cm.decide(rooms, on, vacant, T + 59 * MIN, pin))
    assert wanted(cm.decide(rooms, on, vacant, T + 61 * MIN, pin))["ac"][2] == "unoccupied_standby"


def test_the_office_is_preconditioned_before_the_usual_arrival():
    cm = ControlManager()
    pin = inputs(offices={"p-1": "office-1"})
    cm.card_reads([{"role": "professor", "pseudonym": "p-1", "simulated_at": T}], pin)   # Monday 09:00
    learn(cm, "office-1", 2.0)
    tuesday = T + DAY
    rooms, vacant = {"office-1": room(co2=450, temp=17.0)}, {"office-1": "unoccupied"}
    assert "ac" not in wanted(cm.decide(rooms, devices(room_id="office-1"), vacant, tuesday - 16 * MIN, pin))
    d = cm.decide(rooms, devices(room_id="office-1"), vacant, tuesday - 15 * MIN, pin)
    assert wanted(d)["ac"] == ("on", 22.0, "arrival_precondition")
    assert d[0].reason == "Before the usual arrival: AC on 15 min ahead to reach 22.0 C"   # no time: SDD 5.3
    # The card read today takes over from the usual time
    cm.card_reads([{"role": "professor", "pseudonym": "p-1", "simulated_at": tuesday - 2 * MIN}], pin)
    assert wanted(cm.decide(rooms, devices(room_id="office-1"), vacant, tuesday - MIN, pin))["ac"][2] == \
        "card_arrival"


def test_pre_conditioning_for_the_usual_arrival_ends_20_min_after_it():
    cm = ControlManager()
    pin = inputs(offices={"p-1": "office-1"})
    cm.card_reads([{"role": "professor", "pseudonym": "p-1", "simulated_at": T}], pin)   # Monday 09:00
    learn(cm, "office-1", 2.0)
    tuesday = T + DAY
    rooms, vacant = {"office-1": room(co2=450, temp=17.0)}, {"office-1": "unoccupied"}
    cm.decide(rooms, devices(room_id="office-1"), vacant, tuesday - 15 * MIN, pin)       # 08:45: On
    on = devices("on", setpoint=22.0, room_id="office-1")
    cm.decide(rooms, on, vacant, tuesday - 14 * MIN, pin)                               # applied at 08:45
    assert "ac" not in wanted(cm.decide(rooms, on, vacant, tuesday + 20 * MIN, pin))
    # Nobody after 09:20 and no Card Read Event: Standby (the professor may not come today)
    assert wanted(cm.decide(rooms, on, vacant, tuesday + 21 * MIN, pin))["ac"] == ("standby", None, "unoccupied_standby")


def test_rule_based_control_ignores_card_reads_and_arrivals():
    cm = ControlManager()
    rule = inputs("rule_based", offices={"p-1": "office-1"})
    cm.card_reads([{"role": "professor", "pseudonym": "p-1", "simulated_at": T}], rule)
    d = cm.decide({"office-1": room(co2=450, temp=17.0)}, devices(room_id="office-1"), {"office-1": "unoccupied"},
                  T + MIN, rule)
    assert "ac" not in wanted(d)


# ------------------------------------------------------------------ air quality


def test_predictive_ventilates_when_the_co2_trend_reaches_900_ppm():
    occupied = {"classroom-1": "occupied"}
    for mode, first in (("predictive", 4), ("rule_based", None)):
        cm, seen = ControlManager(), None
        for k in range(6):                                              # 600 ... 800 ppm, 40 ppm per minute
            at = T + k * MIN
            d = wanted(cm.decide({"classroom-1": room(co2=600 + 40 * k, read_at=at)},
                                 devices("on", setpoint=22.0), occupied, at, inputs(mode)))
            if "vent" in d and seen is None:
                seen = k
                assert d["vent"] == ("on", None, "co2_forecast")
        assert seen == first, mode


def test_the_purifier_starts_early_only_in_predictive_control():
    occ = {"classroom-1": "occupied"}
    ac_on = devices("on", setpoint=22.0)
    assert wanted(ControlManager().decide({"classroom-1": room(pm=12)}, ac_on, occ, T, inputs()))["purifier"] == \
        ("on", None, "pm25_near_limit")
    assert "purifier" not in wanted(ControlManager().decide({"classroom-1": room(pm=12)}, ac_on, occ, T,
                                                            inputs("rule_based")))
    assert wanted(ControlManager().decide({"classroom-1": room(pm=16)}, ac_on, occ, T,
                                          inputs("rule_based")))["purifier"] == ("on", None, "pm25_high")
    assert "purifier" not in wanted(ControlManager().decide({"classroom-1": room(pm=12)}, devices(),
                                                            {"classroom-1": "unoccupied"}, T, inputs()))
