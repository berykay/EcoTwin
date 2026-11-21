"""Anomaly Alert (UR-PM-07) and stuck-sensor Alert (UR-PM-08) of the AlertManager."""

from __future__ import annotations

from datetime import datetime, timedelta

from app.twin import alerts
from app.twin.alerts import AlertManager
from app.twin.control import ControlInputs, ControlManager, ControlSettings, Override, RoomLimits
from app.twin.ingest import ActuatorStatus, RoomState

T = datetime.fromisoformat("2026-11-09T09:00:00+03:00")    # a Monday
MIN = timedelta(minutes=1)
FUTURE = T + timedelta(days=365)


def room(co2=600.0, pm=5.0, temp=21.0, rh=40.0):
    q = {"co2_ppm": co2, "pm25_ugm3": pm, "temperature_c": temp, "relative_humidity_pct": rh}
    return RoomState(quantities=q, quantity_at={k: FUTURE for k in q}, window_state="closed")


def devices(ac="standby", vent="standby", purifier="standby", room_id="classroom-1"):
    out = {f"{room_id}.ac": ActuatorStatus(ac, 21.0, None), f"{room_id}.purifier": ActuatorStatus(purifier, None, None)}
    if room_id.startswith("classroom"):
        out[f"{room_id}.vent"] = ActuatorStatus(vent, None, None)
    return out


def step(am, now, rooms, acts, occupied, intended=lambda a: False):
    """One evaluation, as the TwinService runs it; returns the raised Conditions and the cleared keys."""
    holding = am.conditions(now, rooms, acts, lambda r: occupied, lambda r: RoomLimits(), lambda r: timedelta(0),
                            set(), {}, T, False, intended)
    raised, cleared = am.evaluate(now, holding)
    for i, c in enumerate(raised):
        am.active[c.key] = i
    for k in cleared:
        am.active.pop(k)
    return raised, cleared


def noisy(k):
    """A healthy Room: every reading moves a little each minute."""
    return {"classroom-1": room(co2=600 + k % 3, pm=5 + 0.1 * (k % 2), temp=21 + 0.01 * (k % 4), rh=40 + 0.1 * (k % 2))}


# ------------------------------------------------------------------ UR-PM-07


def test_an_actuator_on_in_an_unoccupied_room_for_20_min_raises_an_anomaly():
    am = AlertManager()
    on = devices(purifier="on")
    for k in range(20):
        assert step(am, T + k * MIN, noisy(k), on, occupied=False)[0] == []
    [c] = step(am, T + 20 * MIN, noisy(20), on, occupied=False)[0]
    assert (c.kind, c.room_id, c.actuator_id) == ("anomaly", "classroom-1", "classroom-1.purifier")
    [row] = am.rows("run", T + 20 * MIN, [c])
    assert (row["kind"], row["actuator_id"], row["sensor_id"], row["severity"]) == \
        ("anomaly", "classroom-1.purifier", None, "warning")
    # Switched to Standby: cleared 5 min later (UR-AL-05)
    off = devices()
    for k in range(21, 26):
        assert step(am, T + k * MIN, noisy(k), off, occupied=False)[1] == []
    assert step(am, T + 26 * MIN, noisy(26), off, occupied=False)[1] == [c.key]


def test_no_anomaly_while_the_room_is_occupied_or_ecotwin_keeps_the_actuator_on():
    am = AlertManager()
    on = devices(ac="on")
    for k in range(40):
        assert step(am, T + k * MIN, noisy(k), on, occupied=True)[0] == []
    am = AlertManager()
    for k in range(40):                     # pre-conditioning or the Manual baseline schedule
        assert step(am, T + k * MIN, noisy(k), on, occupied=False, intended=lambda a: a.endswith(".ac"))[0] == []


def test_the_control_cycle_tells_which_actuators_it_keeps_on():
    cm = ControlManager()
    timetable = [("classroom-1", T + 20 * MIN, T + 110 * MIN)]
    cm.decide({"classroom-1": room()}, devices(), {"classroom-1": "unoccupied"}, T,
              ControlInputs(settings=ControlSettings("rule_based"), timetable=timetable))
    assert cm.intends_on("classroom-1.ac")                     # class pre-conditioning (UR-CT-03)
    assert not cm.intends_on("classroom-1.purifier")           # Standby: an On purifier is an anomaly
    override = Override("classroom-1.purifier", "on", None, T + 60 * MIN)
    cm.decide({"classroom-1": room()}, devices(), {"classroom-1": "unoccupied"}, T + MIN,
              ControlInputs(timetable=timetable, overrides={"classroom-1.purifier": override}))
    assert not cm.intends_on("classroom-1.purifier")           # an Occupant's override is not EcoTwin's plan
    cm.decide({"classroom-1": room()}, devices(), {}, T, ControlInputs(settings=ControlSettings("manual")))
    assert cm.intends_on("classroom-1.vent")                   # Manual baseline: working hours


# ------------------------------------------------------------------ UR-PM-08


def test_a_sensor_whose_readings_all_stay_unchanged_for_30_min_raises_a_sensor_alert():
    am = AlertManager()
    acts = devices(ac="on")
    stuck = lambda k: {"classroom-1": room(co2=812.0, pm=5.4, temp=21 + 0.01 * (k % 4), rh=40 + 0.1 * (k % 2))}
    for k in range(30):
        assert step(am, T + k * MIN, stuck(k), acts, occupied=True)[0] == []
    [c] = step(am, T + 30 * MIN, stuck(30), acts, occupied=True)[0]
    assert (c.kind, c.sensor_id) == ("stuck", "classroom-1.aq")
    assert "co2_ppm 812" in c.message and "pm25_ugm3 5.4" in c.message
    [row] = am.rows("run", T + 30 * MIN, [c])
    assert (row["kind"], row["sensor_id"]) == ("sensor", "classroom-1.aq")       # a Sensor Alert (URD)
    assert alerts.code(row["kind"], row["message"]) == "sensor_stuck"
    assert alerts.key_of(row["kind"], row["room_id"], row["sensor_id"], None, row["message"]) == c.key


def test_one_steady_quantity_of_a_moving_sensor_is_no_stuck_sensor():
    # A steady room: the temperature stays on one 0.1 C step for an hour, the humidity still moves.
    am = AlertManager()
    acts = devices(ac="on")
    for k in range(90):
        rooms = {"classroom-1": room(co2=600 + k % 3, pm=5 + 0.1 * (k % 2), temp=21.1, rh=40 + 0.1 * (k % 2))}
        assert step(am, T + k * MIN, rooms, acts, occupied=True)[0] == []


def test_only_occupied_minutes_count_and_a_change_starts_again():
    am = AlertManager()
    acts = devices()
    flat = {"classroom-1": room(co2=420.0, pm=2.0, temp=21.0, rh=45.0)}
    for k in range(120):                                       # all night unchanged, but nobody in
        assert step(am, T + k * MIN, flat, acts, occupied=False)[0] == []
    for k in range(120, 149):                                  # 29 occupied minutes
        assert step(am, T + k * MIN, flat, acts, occupied=True)[0] == []
    changed = {"classroom-1": room(co2=421.0, pm=2.1, temp=21.1, rh=45.1)}
    assert step(am, T + 149 * MIN, changed, acts, occupied=True)[0] == []
    for k in range(150, 179):
        assert step(am, T + k * MIN, changed, acts, occupied=True)[0] == []
    raised = step(am, T + 179 * MIN, changed, acts, occupied=True)[0]
    assert sorted(c.sensor_id for c in raised) == ["classroom-1.aq", "classroom-1.th"]   # one per Sensor


def test_healthy_readings_raise_nothing():
    am = AlertManager()
    for k in range(200):
        assert step(am, T + k * MIN, noisy(k), devices(ac="on"), occupied=True)[0] == []


def test_the_alert_code_tells_the_two_sensor_alerts_apart():
    assert alerts.code("sensor", "No reading from classroom-1.aq for 180 s") == "sensor_silent"
    assert alerts.code("sensor", None) == "sensor_silent"
    assert alerts.code("co2", "CO2 1250 ppm above 1200 ppm") == "co2"
    assert alerts.key_of("anomaly", "office-1", None, "office-1.ac", "m") == ("anomaly", "office-1", None, "office-1.ac")
