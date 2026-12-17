"""Anticipatory-action triggers."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

TriggerStatus = Literal["met", "watch", "not_met", "no_data", "inactive"]


class TriggerIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    iso3: str = Field(pattern=r"^[A-Za-z]{3}$")
    commodity: str = Field(pattern=r"^[a-z_]{2,32}$")
    horizon: Literal[1, 3] = 3
    threshold: float = Field(ge=0.05, le=0.95)
    watch_threshold: float | None = Field(default=None, ge=0, le=0.95)
    consecutive: int = Field(default=1, ge=1, le=6)
    action: str = Field(default="", max_length=500)
    is_active: bool = True

    @model_validator(mode="after")
    def _watch_below_threshold(self) -> "TriggerIn":
        if self.watch_threshold is not None and self.watch_threshold > self.threshold:
            raise ValueError("watch_threshold must not exceed threshold")
        return self


class TriggerUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    threshold: float | None = Field(default=None, ge=0.05, le=0.95)
    watch_threshold: float | None = Field(default=None, ge=0, le=0.95)
    consecutive: int | None = Field(default=None, ge=1, le=6)
    action: str | None = Field(default=None, max_length=500)
    is_active: bool | None = None


class TriggerPoint(BaseModel):
    origin_month: date
    target_month: date
    spike_prob: float
    model_version: str
    met: bool


class TriggerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    iso3: str
    country: str
    commodity: str
    horizon: int
    threshold: float
    watch_threshold: float | None
    consecutive: int
    action: str
    is_active: bool
    created_at: datetime
    status: TriggerStatus
    latest: TriggerPoint | None
    streak: int  # consecutive latest forecasts at or above the threshold
    met_since: date | None  # origin month at which the current "met" run began
    history: list[TriggerPoint]


class TriggersOut(BaseModel):
    is_demo: bool
    items: list[TriggerOut]
