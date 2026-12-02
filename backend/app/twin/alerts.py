"""AlertManager (SDD 2.4 "raise and clear Alerts", 3.1).

Evaluated on every complete step, and on a Degraded step for the Connection
Alert. A condition must hold for its time before the Alert is raised; a raised
Alert is cleared when its condition has ceased for 5 min (UR-AL-05).

- comfort: Occupied Room, air temperature outside the Comfort Band, 15 min (UR-AL-01)
- co2: Occupied Room, CO2 above 1200 ppm, 10 min (UR-AL-02)
- pm25: Occupied Room, PM2.5 above 35 ug/m3, 10 min (UR-AL-03)
- window: window open while the air conditioner is On, 60 s (UR-WN-02)
- sensor: no sample from a Sensor for 180 s (UR-DA-07)
- stuck: Occupied Room, every Room Quantity of a Sensor unchanged for 30 min (UR-PM-08);
  stored as a Sensor Alert (kind "sensor") of that Sensor
- anomaly: Unoccupied Room, an Actuator reported On for 20 min (UR-PM-07), unless EcoTwin
  itself keeps it On (pre-conditioning, the Manual baseline schedule)
- capacity: the CO2 mass-balance Headcount of a Classroom exceeds its capacity for 5 min and
  was clipped (use case V, 4B); stored as an anomaly Alert (kind "anomaly") of that Room
- connection: EcoTwin is Degraded (SDD 2.3)

The API tells the two Sensor Alerts and the two anomaly Alerts apart by ``code`` (see ``code()``).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Callable

from app.twin.control import fresh

CLEAR_AFTER = timedelta(minutes=5)       # UR-AL-05
HOLD = {"comfort": timedelta(minutes=15), "co2": timedelta(minutes=10), "pm25": timedelta(minutes=10),
        "window": timedelta(seconds=60), "sensor": timedelta(0), "connection": timedelta(0),
        "stuck": timedelta(0), "anomaly": timedelta(minutes=20),      # UR-PM-07
        "capacity": timedelta(minutes=5)}    # a one-minute overshoot of a noisy slope is no anomaly
CO2_ALERT_PPM, PM25_ALERT_UGM3 = 1200.0, 35.0
SENSOR_SILENT = timedelta(seconds=180)   # UR-DA-07
STUCK_AFTER = timedelta(minutes=30)      # UR-PM-08
STUCK_TEXT = "unchanged for 30 min"      # in the message of a stuck-sensor Alert; see code()
CAPACITY_TEXT = "above the room capacity"   # in the message of a capacity anomaly; see code()
SEVERITY = {"connection": "critical", "sensor": "warning"}
STORED_KIND = {"stuck": "sensor",        # both are a Sensor Alert in the URD and in the alerts table
               "capacity": "anomaly"}    # an anomaly of the occupancy estimate (use case V, 4B)
# The Room Quantities and the Sensor that measures each (SDD 5.3: <room>.th, <room>.aq).
QUANTITY_SENSOR = {"temperature_c": "th", "relative_humidity_pct": "th", "co2_ppm": "aq", "pm25_ugm3": "aq"}
ACTUATORS = ("ac", "vent", "purifier")


def code(kind: str, message: str | None) -> str:
    """The Alert code the API reports: the kind, with a Sensor Alert told apart by its cause,
    ``sensor_silent`` (UR-DA-07) or ``sensor_stuck`` (UR-PM-08)."""
    if kind == "sensor":
        return "sensor_stuck" if message and STUCK_TEXT in message else "sensor_silent"
    if kind == "anomaly" and message and CAPACITY_TEXT in message:
        return "occupancy_capacity"
    return kind


def key_of(kind: str, room_id: str | None, sensor_id: str | None, actuator_id: str | None,
           message: str | None) -> tuple:
    """The key of a stored Alert, as Condition.key gives it (to restore open Alerts after a restart)."""
    internal = {"sensor_stuck": "stuck", "occupancy_capacity": "capacity"}
    return internal.get(code(kind, message), kind), room_id, sensor_id, actuator_id


@dataclass(frozen=True)
class Condition:
    kind: str
    room_id: str | None
    sensor_id: str | None
    message: str
    actuator_id: str | None = None

    @property
    def key(self) -> tuple[str, str | None, str | None, str | None]:
        return self.kind, self.room_id, self.sensor_id, self.actuator_id


class AlertManager:
    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self._since: dict[tuple, datetime] = {}       # condition true since
        self._ceased: dict[tuple, datetime] = {}      # condition of a raised Alert false since
        self.active: dict[tuple, Any] = {}            # key -> alert id in the store
        self._unchanged: dict[tuple[str, str], tuple[float, datetime]] = {}   # (room, quantity) -> value, since

    def conditions(self, now: datetime, rooms: dict, actuators: dict, occupied: Callable[[str], bool],
                   limits: Callable[[str], Any], window_ac_for: Callable[[str], timedelta],
                   sensors: set[str], sensor_at: dict[str, datetime], run_start: datetime | None,
                   degraded: bool, intended_on: Callable[[str], bool] = lambda actuator_id: False,
                   capacity_exceeded: set[str] | None = None) -> list[Condition]:
        """Conditions that hold now; window_ac_for gives how long a window has been open with the AC On,
        intended_on whether EcoTwin itself keeps an Actuator On (then it is no anomaly),
        capacity_exceeded the Rooms whose CO2 mass-balance Headcount was clipped to the capacity."""
        out = []
        if degraded:
            out.append(Condition("connection", None, None, "No complete data from the floor: Commands paused"))
        for room_id in sorted(capacity_exceeded or ()):
            out.append(Condition("capacity", room_id, None,
                                 f"CO2 mass-balance headcount {CAPACITY_TEXT} of {room_id}"))
        for room_id, room in sorted(rooms.items()):
            is_occupied = occupied(room_id)
            out += self._stuck(room_id, room, is_occupied, now)
            if not is_occupied:
                for kind in ACTUATORS:
                    actuator_id = f"{room_id}.{kind}"
                    a = actuators.get(actuator_id)
                    if a is not None and a.operating_state == "on" and not intended_on(actuator_id):
                        out.append(Condition("anomaly", room_id, None,
                                             f"{actuator_id} On in an unoccupied room", actuator_id))
            if is_occupied:
                lim = limits(room_id)
                temp = fresh(room, "temperature_c", now)
                if temp is not None and not lim.comfort_min_c <= temp <= lim.comfort_max_c:
                    out.append(Condition("comfort", room_id, None,
                                         f"Temperature {temp:.1f} C outside {lim.comfort_min_c:g}-{lim.comfort_max_c:g} C"))
                co2 = fresh(room, "co2_ppm", now)
                if co2 is not None and co2 > CO2_ALERT_PPM:
                    out.append(Condition("co2", room_id, None, f"CO2 {co2:.0f} ppm above 1200 ppm"))
                pm = fresh(room, "pm25_ugm3", now)
                if pm is not None and pm > PM25_ALERT_UGM3:
                    out.append(Condition("pm25", room_id, None, f"PM2.5 {pm:.1f} ug/m3 above 35 ug/m3"))
            ac = actuators.get(f"{room_id}.ac")
            if room.window_state == "open" and ac is not None and ac.operating_state == "on":
                out.append(Condition("window", room_id, None, "Window open while the air conditioner is on"))
        for sensor_id in sorted(sensors):
            last = sensor_at.get(sensor_id, run_start)
            if last is not None and now - last >= SENSOR_SILENT:
                out.append(Condition("sensor", sensor_id.rsplit(".", 1)[0], sensor_id,
                                     f"No reading from {sensor_id} for 180 s"))
        self._window_ac_for = window_ac_for
        return out

    def _stuck(self, room_id: str, room: Any, is_occupied: bool, now: datetime) -> list[Condition]:
        """UR-PM-08: a Sensor whose Room Quantities have all stopped changing during 30 min of an
        Occupied Room. A stuck Sensor freezes its whole output; one quantity alone can stay on
        the same reported step for longer than 30 min in a steady Room (temperature at 0.1 C,
        SDD Table 11). The time counts only while the Room is Occupied and the Sensor reports
        (UR-DA-07 covers silence). docs/contracts/control-interpretations.md, item 15."""
        frozen: dict[str, list[tuple[str, float]]] = {}
        moving: set[str] = set()
        for quantity, sensor in QUANTITY_SENSOR.items():
            value = fresh(room, quantity, now)
            if not is_occupied or value is None:
                self._unchanged.pop((room_id, quantity), None)
                moving.add(sensor)
                continue
            seen = self._unchanged.get((room_id, quantity))
            if seen is None or seen[0] != value:
                self._unchanged[(room_id, quantity)] = (value, now)
                moving.add(sensor)
            elif now - seen[1] >= STUCK_AFTER:
                frozen.setdefault(sensor, []).append((quantity, value))
            else:
                moving.add(sensor)
        out = []
        for sensor, readings in frozen.items():
            if sensor in moving:
                continue
            sensor_id = f"{room_id}.{sensor}"
            values = ", ".join(f"{q} {v:g}" for q, v in readings)
            out.append(Condition("stuck", room_id, sensor_id,
                                 f"{sensor_id} {STUCK_TEXT} in an occupied room ({values})"))
        return out

    def evaluate(self, now: datetime, holding: list[Condition]) -> tuple[list[Condition], list[tuple]]:
        """(Conditions to raise now, keys of Alerts to clear now)."""
        current = {c.key: c for c in holding}
        raise_now = []
        for key, condition in current.items():
            self._ceased.pop(key, None)
            since = self._since.setdefault(key, now)
            held = now - since
            if key[0] == "window":
                held = max(held, self._window_ac_for(condition.room_id))
            if key not in self.active and held >= HOLD[key[0]]:
                raise_now.append(condition)
        for key in [k for k in self._since if k not in current]:
            del self._since[key]
        clear_now = []
        for key in list(self.active):
            if key in current:
                continue
            ceased = self._ceased.setdefault(key, now)
            if now - ceased >= CLEAR_AFTER:
                clear_now.append(key)
                del self._ceased[key]
        return raise_now, clear_now

    def rows(self, run_id: str, now: datetime, raised: list[Condition]) -> list[dict[str, Any]]:
        return [{"run_id": run_id, "kind": STORED_KIND.get(c.kind, c.kind), "severity": SEVERITY.get(c.kind, "warning"),
                 "room_id": c.room_id, "sensor_id": c.sensor_id, "actuator_id": c.actuator_id,
                 "message": c.message, "raised_at": now} for c in raised]
