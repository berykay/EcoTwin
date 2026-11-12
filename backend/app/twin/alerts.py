"""AlertManager (SDD 2.4 "raise and clear Alerts", 3.1).

Evaluated on every complete step, and on a Degraded step for the Connection
Alert. A condition must hold for its time before the Alert is raised; a raised
Alert is cleared when its condition has ceased for 5 min (UR-AL-05).

- comfort: Occupied Room, air temperature outside the Comfort Band, 15 min (UR-AL-01)
- co2: Occupied Room, CO2 above 1200 ppm, 10 min (UR-AL-02)
- pm25: Occupied Room, PM2.5 above 35 ug/m3, 10 min (UR-AL-03)
- window: window open while the air conditioner is On, 60 s (UR-WN-02)
- sensor: no sample from a Sensor for 180 s (UR-DA-07)
- connection: EcoTwin is Degraded (SDD 2.3)
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Callable

from app.twin.control import fresh

CLEAR_AFTER = timedelta(minutes=5)       # UR-AL-05
HOLD = {"comfort": timedelta(minutes=15), "co2": timedelta(minutes=10), "pm25": timedelta(minutes=10),
        "window": timedelta(seconds=60), "sensor": timedelta(0), "connection": timedelta(0)}
CO2_ALERT_PPM, PM25_ALERT_UGM3 = 1200.0, 35.0
SENSOR_SILENT = timedelta(seconds=180)   # UR-DA-07
SEVERITY = {"connection": "critical", "sensor": "warning"}


@dataclass(frozen=True)
class Condition:
    kind: str
    room_id: str | None
    sensor_id: str | None
    message: str

    @property
    def key(self) -> tuple[str, str | None, str | None]:
        return self.kind, self.room_id, self.sensor_id


class AlertManager:
    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self._since: dict[tuple, datetime] = {}       # condition true since
        self._ceased: dict[tuple, datetime] = {}      # condition of a raised Alert false since
        self.active: dict[tuple, Any] = {}            # key -> alert id in the store

    def conditions(self, now: datetime, rooms: dict, actuators: dict, occupied: Callable[[str], bool],
                   limits: Callable[[str], Any], window_ac_for: Callable[[str], timedelta],
                   sensors: set[str], sensor_at: dict[str, datetime], run_start: datetime | None,
                   degraded: bool) -> list[Condition]:
        """Conditions that hold now; window_ac_for gives how long a window has been open with the AC On."""
        out = []
        if degraded:
            out.append(Condition("connection", None, None, "No complete data from the floor: Commands paused"))
        for room_id, room in sorted(rooms.items()):
            if occupied(room_id):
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
        return [{"run_id": run_id, "kind": c.kind, "severity": SEVERITY.get(c.kind, "warning"),
                 "room_id": c.room_id, "sensor_id": c.sensor_id, "actuator_id": None,
                 "message": c.message, "raised_at": now} for c in raised]
