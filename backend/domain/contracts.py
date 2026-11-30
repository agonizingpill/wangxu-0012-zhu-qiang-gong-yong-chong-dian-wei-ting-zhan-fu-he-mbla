"""Domain inputs and typed enums for charging occupancy review."""
from datetime import datetime
from enum import StrEnum
from typing import Annotated

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

TICK_SECONDS = 300
Code = Annotated[str, Field(min_length=2, max_length=60, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]+$")]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)


class Connector(StrEnum):
    TYPE2 = "type2"
    GBT_AC = "gbt_ac"


class ServiceCategory(StrEnum):
    LOAD_TEST = "load_test"
    METER_MAINTENANCE = "meter_maintenance"


class BayInput(Input):
    code: Code
    site: str = Field(min_length=2, max_length=120)
    connector: Connector
    max_kw: float = Field(gt=1, le=100)
    idle_rate_cents: int = Field(ge=1, le=500)


class PlugInput(Input):
    code: Code
    bay_code: Code
    receipt_ref: Code
    connected_at: AwareDatetime
    unplugged_at: AwareDatetime

    @model_validator(mode="after")
    def span(self):
        seconds = (self.unplugged_at - self.connected_at).total_seconds()
        if not 0 < seconds <= 12 * 3600 or seconds % TICK_SECONDS:
            raise ValueError("Plug duration must be a positive number of 5-minute intervals up to 12 hours")
        return self


class GateInput(Input):
    arrival_ticket: Code
    departure_ticket: Code
    entered_at: AwareDatetime
    exited_at: AwareDatetime

    @model_validator(mode="after")
    def pair(self):
        if not self.entered_at < self.exited_at or self.arrival_ticket == self.departure_ticket:
            raise ValueError("Gate evidence requires a distinct, chronological ticket pair")
        return self


class BlockInput(Input):
    reference: Code
    started_at: AwareDatetime
    ended_at: AwareDatetime
    category: ServiceCategory

    @model_validator(mode="after")
    def ordered(self):
        if self.started_at >= self.ended_at:
            raise ValueError("Service interval must start before it ends")
        return self


class TickInput(Input):
    tick_at: AwareDatetime
    watt_hours: int = Field(ge=0, le=15000)
    active_seconds: int = Field(ge=0, le=TICK_SECONDS)


class MeterExport(Input):
    export_ref: Code
    ticks: list[TickInput] = Field(min_length=1, max_length=144)


class DisputeInput(Input):
    reference: Code
    session_code: Code
    billed_idle_minutes: int = Field(ge=1, le=720)
    reason: str = Field(min_length=5, max_length=500)


class SignOff(Input):
    analysis_job: int = Field(gt=0)
    rationale: str = Field(min_length=5, max_length=500)


class CorrectionInput(Input):
    reference: Code
    service_ref: Code
    started_at: AwareDatetime
    ended_at: AwareDatetime
    category: ServiceCategory
    reason: str = Field(min_length=5, max_length=500)

    @model_validator(mode="after")
    def ordered(self):
        if self.started_at >= self.ended_at:
            raise ValueError("Self-test interval must start before it ends")
        return self


class CorrectionSignOff(Input):
    analysis_job: int = Field(gt=0)
    rationale: str = Field(min_length=5, max_length=500)
