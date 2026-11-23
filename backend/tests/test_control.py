"""ControlManager rules and checks (URD v4 UR-CT, UR-WN, UR-RC, UR-CN-06) and the AlertManager."""

from __future__ import annotations

from datetime import datetime, timedelta

from app.twin.alerts import AlertManager
from app.twin.control import ControlInputs, ControlManager, ControlSettings, Override
from app.twin.ingest import ActuatorStatus, RoomState

T = datetime.fromisoformat("2026-11-09T09:00:00+03:00")    # a Monday
MIN = timedelta(minutes=1)


FUTURE = T + timedelta(days=365)     # readings that count as fresh at every "now" of these tests


def room(co2=600.0, pm=5.0, temp=21.0, window="closed", window_changed_at=None, read_at=FUTURE):
    q = {"co2_ppm": co2, "pm25_ugm3": pm, "temperature_c": temp}
    return RoomState(quantities=q, quantity_at={k: read_at for k in q},
                     window_state=window, window_changed_at=window_changed_at)


def devices(ac="standby", vent="standby", purifier="standby", setpoint=22.0, room_id="classroom-1"):
    out = {f"{room_id}.ac": ActuatorStatus(ac, setpoint, None),
           f"{room_id}.purifier": ActuatorStatus(purifier, None, None)}
    if room_id.startswith("classroom"):
        out[f"{room_id}.vent"] = ActuatorStatus(vent, None, None)
    return out


def wanted(decisions):
    return {d.actuator_id.rsplit(".", 1)[1]: (d.operating_state, d.setpoint_c, d.reason_code) for d in decisions}


COLD = ControlInputs(weather=[(T - timedelta(hours=1), 6.0)])


def test_occupied_room_gets_ac_on_inside_the_comfort_band():
    d = wanted(ControlManager().decide({"classroom-1": room()}, devices(), {"classroom-1": "occupied"}, T, COLD))
    assert d == {"ac": ("on", 22.0, "occupied_comfort")}        # the middle of 20-24 C, as the Manual 22 C


def test_unoccupied_room_goes_to_standby():
    d = wanted(ControlManager().decide({"classroom-1": room()}, devices("on", "on", "on"),
                                       {"classroom-1": "unoccupied"}, T, COLD))
    assert d == {"ac": ("standby", None, "unoccupied_standby"), "vent": ("standby", None, "unoccupied_standby"),
                 "purifier": ("standby", None, "unoccupied_standby")}


def test_classroom_is_preconditioned_30_min_before_class():
    soon = ControlInputs(timetable=[("classroom-1", T + 25 * MIN, T + 2 * 60 * MIN)], weather=COLD.weather)
    later = ControlInputs(timetable=[("classroom-1", T + 40 * MIN, T + 2 * 60 * MIN)], weather=COLD.weather)
    occ = {"classroom-1": "unoccupied"}
    assert wanted(ControlManager().decide({"classroom-1": room()}, devices(), occ, T, soon))["ac"][2] == \
        "class_precondition"
    assert "ac" not in wanted(ControlManager().decide({"classroom-1": room()}, devices(), occ, T, later))


def test_a_silent_co2_sensor_keeps_the_fallback_occupancy_state():
    # No estimate: an office counts as Occupied above 700 ppm; a dropout of its CO2 Sensor is no
    # reason to call it empty, for up to 2 h (UR-DA-07 raises the Sensor Alert meanwhile).
    cm, inputs = ControlManager(), ControlInputs()
    def office(co2, read_at):
        return RoomState(quantities={"co2_ppm": co2}, quantity_at={"co2_ppm": read_at})
    assert cm.occupied("office-1", office(820.0, T), {}, inputs, T)
    silent = office(820.0, T)                          # the last reading, older than 180 s from now on
    assert cm.occupied("office-1", silent, {}, inputs, T + 30 * MIN)
    assert cm.occupied("office-1", silent, {}, inputs, T + 120 * MIN)
    assert not cm.occupied("office-1", silent, {}, inputs, T + 121 * MIN)
    cm.occupied("office-2", office(450.0, T), {}, inputs, T)
    assert not cm.occupied("office-2", office(450.0, T), {}, inputs, T + 30 * MIN)   # was empty: stays empty
    assert not ControlManager().occupied("office-3", office(820.0, T), {}, inputs, T + 30 * MIN)  # never read


def test_ac_operating_state_changes_are_10_min_apart():
    cm = ControlManager()
    rooms, occ = {"classroom-1": room()}, {"classroom-1": "occupied"}
    assert wanted(cm.decide(rooms, devices("standby"), occ, T, COLD))["ac"][0] == "on"
    # Applied at the start of the next step (T), reported at its end (T + 1 min).
    cm.decide(rooms, devices("on", setpoint=22.0), occ, T + MIN, COLD)
    vacant = {"classroom-1": "unoccupied"}
    assert "ac" not in wanted(cm.decide(rooms, devices("on"), vacant, T + 5 * MIN, COLD))  # held
    assert cm.held["classroom-1.ac"] == T + 10 * MIN
    assert wanted(cm.decide(rooms, devices("on"), vacant, T + 10 * MIN, COLD))["ac"][0] == "standby"


def test_a_late_applied_command_still_gets_10_full_minutes():
    cm = ControlManager()
    rooms, occ = {"classroom-1": room()}, {"classroom-1": "occupied"}
    cm.decide(rooms, devices("standby"), occ, T, COLD)                 # On sent at T
    cm.decide(rooms, devices("standby"), occ, T + 3 * MIN, COLD)       # not applied yet
    cm.decide(rooms, devices("on", setpoint=22.0), occ, T + 4 * MIN, COLD)   # applied at T + 3 min
    vacant = {"classroom-1": "unoccupied"}
    assert "ac" not in wanted(cm.decide(rooms, devices("on"), vacant, T + 10 * MIN, COLD))
    assert wanted(cm.decide(rooms, devices("on"), vacant, T + 13 * MIN, COLD))["ac"][0] == "standby"


def test_silent_sensor_values_do_not_drive_rules():
    old = room(co2=1500, read_at=T - 10 * MIN)
    d = wanted(ControlManager().decide({"classroom-1": old}, devices("on", setpoint=22.0),
                                       {"classroom-1": "occupied"}, T, COLD))
    assert "vent" not in d


def test_override_holds_an_actuator_no_rule_touches():
    inputs = ControlInputs(weather=COLD.weather,
                           overrides={"classroom-1.vent": Override("classroom-1.vent", "on", None, T + 30 * MIN)})
    d = wanted(ControlManager().decide({"classroom-1": room(co2=800)}, devices("on", setpoint=22.0),
                                       {"classroom-1": "occupied"}, T, inputs))
    assert d["vent"] == ("on", None, "override")


def test_the_setpoint_is_the_middle_of_the_comfort_band():
    from app.twin.control import RoomLimits
    assert ControlManager.comfort_setpoint(RoomLimits(20.0, 24.0)) == 22.0
    assert ControlManager.comfort_setpoint(RoomLimits(21.0, 25.0)) == 23.0     # a band the Operator changed
    assert ControlManager.comfort_setpoint(RoomLimits(20.0, 21.0)) == 20.5


def test_setpoint_change_is_not_held_by_the_10_min_rule():
    cm = ControlManager()
    occ = {"classroom-1": "occupied"}
    cm.decide({"classroom-1": room()}, devices("standby"), occ, T, COLD)
    d = wanted(cm.decide({"classroom-1": room()}, devices("on", setpoint=25.0), occ, T + MIN, COLD))
    assert d["ac"] == ("on", 22.0, "occupied_comfort")


def test_window_open_with_ac_on_for_5_min_switches_it_off_and_closing_switches_it_on():
    cm = ControlManager()
    occ = {"classroom-1": "occupied"}
    opened = T - 20 * MIN
    for minutes in (1, 4):
        r = room(window="open", window_changed_at=opened + 15 * MIN)
        assert "ac" not in wanted(cm.decide({"classroom-1": r}, devices("on", setpoint=22.0), occ,
                                            opened + 15 * MIN + minutes * MIN, COLD))
    r = room(window="open", window_changed_at=opened + 15 * MIN)
    now = opened + 20 * MIN
    assert wanted(cm.decide({"classroom-1": r}, devices("on", setpoint=22.0), occ, now, COLD))["ac"][2] == \
        "window_open_ac_off"
    # Off and the window still open: it stays off.
    for k in (1, 15):     # reported off one step later, window still open for a while
        assert "ac" not in wanted(cm.decide({"classroom-1": r}, devices("standby"), occ, now + k * MIN, COLD))
    # Window closed in an Occupied Room: on again (UR-WN-04), once the 10 min rule allows it.
    d = wanted(cm.decide({"classroom-1": room()}, devices("standby"), occ, now + 16 * MIN, COLD))
    assert d["ac"][0] == "on"


def test_ventilation_and_purifier_rules():
    cm = ControlManager()
    occ = {"classroom-1": "occupied"}
    d = wanted(cm.decide({"classroom-1": room(co2=950, pm=16)}, devices("on", setpoint=22.0), occ, T, COLD))
    assert d["vent"] == ("on", None, "co2_high") and d["purifier"] == ("on", None, "pm25_high")
    for k in range(11):
        d = wanted(cm.decide({"classroom-1": room(co2=650, pm=8)}, devices("on", "on", "on", 22.0), occ,
                             T + (k + 1) * MIN, COLD))
    assert d["vent"] == ("standby", None, "co2_low") and d["purifier"] == ("standby", None, "pm25_low")


def test_override_wins_and_the_setpoint_is_limited():
    ends = T + 30 * MIN
    inputs = ControlInputs(weather=COLD.weather,
                           overrides={"classroom-1.ac": Override("classroom-1.ac", "on", 30.0, ends)})
    d = ControlManager().decide({"classroom-1": room()}, devices(), {"classroom-1": "unoccupied"}, T, inputs)
    [ac] = [x for x in d if x.actuator_id == "classroom-1.ac"]
    assert (ac.operating_state, ac.setpoint_c, ac.source) == ("on", 26.0, "override")
    # After the override ends, automatic control is back.
    later = ControlManager().decide({"classroom-1": room()}, devices("on", setpoint=26.0),
                                    {"classroom-1": "unoccupied"}, ends + MIN, inputs)
    assert wanted(later)["ac"][2] == "unoccupied_standby"


def test_pending_command_is_not_repeated():
    cm = ControlManager()

    class P:
        operating_state, setpoint_c = "on", 22.0

    d = cm.decide({"classroom-1": room()}, devices("standby"), {"classroom-1": "occupied"}, T, COLD,
                  {"classroom-1.ac": P()})
    assert "ac" not in wanted(d)


def test_manual_baseline_schedule():
    inputs = ControlInputs(settings=ControlSettings(control_mode="manual"))
    day = wanted(ControlManager().decide({"office-1": room()}, devices(room_id="office-1"), {}, T, inputs))
    assert day == {"ac": ("on", 22.0, "manual_schedule_on"), "purifier": ("on", None, "manual_schedule_on")}
    night = wanted(ControlManager().decide({"office-1": room()}, devices("on", purifier="on", room_id="office-1"),
                                           {}, T.replace(hour=20), inputs))
    assert night["ac"][0] == "standby"


def test_occupancy_fallback_before_the_first_estimate():
    cm = ControlManager()
    inputs = ControlInputs(timetable=[("classroom-1", T - 10 * MIN, T + 60 * MIN)])
    assert cm.occupied("classroom-1", room(), {}, inputs, T)
    assert not cm.occupied("office-1", room(co2=500), {}, inputs, T)
    assert cm.occupied("office-1", room(co2=800), {}, inputs, T)
    assert not cm.occupied("classroom-1", room(), {"classroom-1": "unoccupied"}, inputs, T)


# ---------------------------------------------------------------- alerts

def run_alerts(am, now, rooms, acts, occupied=True, sensors=frozenset(), sensor_at=None, degraded=False,
               window_for=timedelta(0)):
    from app.twin.control import RoomLimits
    holding = am.conditions(now, rooms, acts, lambda r: occupied, lambda r: RoomLimits(), lambda r: window_for,
                            set(sensors), sensor_at or {}, T, degraded)
    raised, cleared = am.evaluate(now, holding)
    for i, c in enumerate(raised):
        am.active[c.key] = i
    for k in cleared:
        am.active.pop(k)
    return [c.kind for c in raised], [k[0] for k in cleared]


def test_co2_alert_after_10_min_and_cleared_5_min_after():
    am = AlertManager()
    high = {"classroom-1": room(co2=1300)}
    for k in range(10):
        assert run_alerts(am, T + k * MIN, high, devices("on")) == ([], [])
    assert run_alerts(am, T + 10 * MIN, high, devices("on")) == (["co2"], [])
    ok = {"classroom-1": room(co2=800)}
    for k in range(11, 15):
        assert run_alerts(am, T + k * MIN, ok, devices("on")) == ([], [])
    assert run_alerts(am, T + 16 * MIN, ok, devices("on")) == ([], ["co2"])


def test_window_sensor_and_connection_alerts():
    am = AlertManager()
    open_room = {"classroom-1": room(window="open")}
    assert run_alerts(am, T, open_room, devices("on"), window_for=timedelta(seconds=60))[0] == ["window"]
    am = AlertManager()
    raised, _ = run_alerts(am, T + 3 * MIN, {}, {}, sensors={"classroom-1.aq"},
                           sensor_at={"classroom-1.aq": T - MIN})
    assert raised == ["sensor"]
    am = AlertManager()
    assert run_alerts(am, T, {}, {}, degraded=True)[0] == ["connection"]


def test_purifier_follows_ur_ct_06_in_rule_based_control():
    occ, vacant = {"classroom-1": "occupied"}, {"classroom-1": "unoccupied"}
    d = wanted(ControlManager().decide({"classroom-1": room(pm=16)}, devices("on", setpoint=22.0), occ, T, COLD))
    assert d["purifier"] == ("on", None, "pm25_high")
    d = wanted(ControlManager().decide({"classroom-1": room(pm=12)}, devices("on", setpoint=22.0), occ, T, COLD))
    assert "purifier" not in d                    # the early start at 10 is Predictive control only
    d = wanted(ControlManager().decide({"classroom-1": room(pm=16)}, devices(), vacant, T, COLD))
    assert "purifier" not in d                    # already Standby in an empty Room: nothing to send
