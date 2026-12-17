"""Feedback on published forecasts."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Verdict = Literal["useful", "too_high", "too_low", "missing_context", "data_problem"]


class FeedbackIn(BaseModel):
    forecast_id: int = Field(ge=1)
    verdict: Verdict
    comment: str = Field(default="", max_length=1000)


class FeedbackUpdate(BaseModel):
    resolved: bool


class FeedbackOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    iso3: str
    country: str
    commodity: str
    origin_month: date
    horizon: int
    model_version: str
    p50: float
    spike_prob: float
    verdict: Verdict
    comment: str
    resolved: bool
    created_at: datetime
    mine: bool


class FeedbackSummary(BaseModel):
    verdict: Verdict
    count: int


class FeedbackListOut(BaseModel):
    items: list[FeedbackOut]
    summary: list[FeedbackSummary]
    open: int
