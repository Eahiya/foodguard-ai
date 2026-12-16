"""What-if scenario request and response."""

from __future__ import annotations

from datetime import date
from typing import Any

from pydantic import BaseModel, Field


class Adjustments(BaseModel):
    """Driver shocks. Percentages are relative changes (20 means +20%)."""

    fuel_pct: float = Field(default=0, ge=-80, le=300, description="Brent crude price change")
    fx_pct: float = Field(
        default=0,
        ge=-80,
        le=300,
        description="Change in local currency units per US$ (positive = depreciation)",
    )
    rainfall_sigma: float = Field(
        default=0, ge=-4, le=4, description="Rainfall anomaly shift, in standard deviations"
    )
    conflict_pct: float = Field(
        default=0, ge=-100, le=500, description="Change in conflict events and fatalities"
    )
    intl_price_pct: float = Field(
        default=0, ge=-80, le=300, description="World price change for this commodity"
    )


class WhatIfRequest(BaseModel):
    iso3: str = Field(pattern=r"^[A-Za-z]{3}$")
    commodity: str = Field(pattern=r"^[a-z_]{2,32}$")
    adjustments: Adjustments = Field(default_factory=Adjustments)


class ScenarioForecast(BaseModel):
    horizon: int
    target_month: date
    p10: float
    p50: float
    p90: float
    spike_prob: float
    shap: dict[str, Any]
    grouped: dict[str, Any]
    narrative: str


class HorizonDelta(BaseModel):
    horizon: int
    p50_pct: float
    spike_prob: float


class FeatureChange(BaseModel):
    feature: str
    before: float | None
    after: float | None


class WhatIfResponse(BaseModel):
    iso3: str
    commodity: str
    origin_month: date
    last_price: float
    model_version: str
    is_demo: bool
    adjustments: Adjustments
    feature_changes: list[FeatureChange]
    baseline: list[ScenarioForecast]
    scenario: list[ScenarioForecast]
    delta: list[HorizonDelta]
