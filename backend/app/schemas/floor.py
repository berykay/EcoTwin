"""Messages of the full-floor simulator that the backend reads (contract section 5)."""

from __future__ import annotations

from typing import Literal

from pydantic import AwareDatetime, BaseModel, Field

ID_PATTERN = r"^[A-Za-z0-9._-]{1,64}$"
Quantity = Literal["temperature_c", "relative_humidity_pct", "co2_ppm", "pm25_ugm3"]


class Sample(BaseModel):
    sensor_id: str
    quantity: Quantity
    value: float


class FloorTelemetry(BaseModel):
    """IF-01: the sensor readings of one Room at the end of a step."""

    schema_version: Literal[1]
    run_id: str = Field(pattern=ID_PATTERN)
    message_id: str
    room_id: str = Field(pattern=ID_PATTERN)
    step: int = Field(ge=0)
    simulated_at: AwareDatetime
    samples: list[Sample] = Field(min_length=1)

    def readings(self) -> dict[str, float]:
        return {sample.quantity: sample.value for sample in self.samples}


class Actuator(BaseModel):
    actuator_id: str
    operating_state: Literal["on", "standby"]
    setpoint_c: float | None
    energy_wh: int = Field(ge=0)
    last_command_id: str | None


class FloorActuators(BaseModel):
    """IF-02: device states and energy of one Room during a step."""

    schema_version: Literal[1]
    run_id: str = Field(pattern=ID_PATTERN)
    message_id: str
    room_id: str = Field(pattern=ID_PATTERN)
    step: int = Field(ge=0)
    simulated_at: AwareDatetime
    window_state: Literal["open", "closed"]
    actuators: list[Actuator]

    def device(self, kind: str) -> Actuator | None:
        """The Actuator `<room_id>.<kind>` (ac, vent, purifier), or None if the Room has none."""
        return next((a for a in self.actuators if a.actuator_id == f"{self.room_id}.{kind}"), None)
