from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictFloat, StrictInt, model_validator

# JSON numbers may arrive as ints or floats; bools and strings are rejected.
# The range checks also reject NaN and Infinity.
Number = StrictInt | StrictFloat

Minutes = Annotated[StrictInt, Field(ge=5, le=240)]
People = Annotated[StrictInt, Field(ge=0, le=40)]
OutdoorTemperature = Annotated[Number, Field(ge=-20, le=45)]
HeatingW = Annotated[Number, Field(ge=0, le=10000)]
StartCo2 = Annotated[Number, Field(ge=350, le=5000)]
StartTemperature = Annotated[Number, Field(ge=-20, le=60)]

MAX_CHANGES = 20
INPUT_FIELDS = frozenset(
    {"people", "ventilation_on", "window_open", "outdoor_temperature_c", "heating_w"}
)


class _Strict(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")


class Start(_Strict):
    co2_ppm: StartCo2
    temperature_c: StartTemperature


class Baseline(_Strict):
    people: People
    ventilation_on: bool
    window_open: bool
    outdoor_temperature_c: OutdoorTemperature
    heating_w: HeatingW


class Change(_Strict):
    from_minute: Annotated[StrictInt, Field(ge=0)]
    to_minute: Annotated[StrictInt, Field(ge=1)]
    people: People | None = None
    ventilation_on: bool | None = None
    window_open: bool | None = None
    outdoor_temperature_c: OutdoorTemperature | None = None
    heating_w: HeatingW | None = None

    @model_validator(mode="after")
    def valid_range_and_fields(self):
        if self.from_minute >= self.to_minute:
            raise ValueError("from_minute must be less than to_minute")
        given = self.model_fields_set & INPUT_FIELDS
        if not given:
            raise ValueError("a change must set at least one input field")
        if any(getattr(self, name) is None for name in given):
            raise ValueError("input fields must not be null")
        return self


class ForecastRequest(_Strict):
    room_id: Literal["classroom-1"]
    minutes: Minutes
    start: Start
    baseline: Baseline
    changes: list[Change] = Field(default_factory=list, max_length=MAX_CHANGES)

    @model_validator(mode="after")
    def changes_within_horizon(self):
        for change in self.changes:
            if change.to_minute > self.minutes:
                raise ValueError("to_minute must not exceed minutes")
        return self
