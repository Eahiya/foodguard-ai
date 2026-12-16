"""Response schemas for the read endpoints."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class SeriesCoverage(BaseModel):
    commodity: str
    months: int
    first_month: date | None
    last_month: date | None
    qualifies: bool


class CountryOut(BaseModel):
    iso3: str
    name: str
    region: str
    m49: int
    lat: float
    lon: float
    coverage: list[SeriesCoverage]


class CommodityOut(BaseModel):
    code: str
    label: str
    unit: str
    countries: int
    qualifying_countries: int
    first_month: date | None
    last_month: date | None
    observations: int


class OverviewItem(BaseModel):
    iso3: str
    name: str
    region: str
    m49: int
    lat: float
    lon: float
    forecast_id: int
    spike_prob: float
    alps_band: str
    p50: float
    anomaly_flag: bool
    origin_month: date
    data_as_of: date


class OverviewOut(BaseModel):
    commodity: str
    horizon: int
    month: date | None
    model_version: str | None
    is_demo: bool
    items: list[OverviewItem]
    available_months: list[date]


class SeriesPoint(BaseModel):
    month: date
    price_local: float
    price_usd: float | None
    imputed: bool
    alps: float | None
    alps_band: str | None


class SeriesOut(BaseModel):
    iso3: str
    country: str
    commodity: str
    currency: str | None
    unit: str | None
    source: str | None
    is_demo: bool
    points: list[SeriesPoint]


class ForecastOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    iso3: str
    commodity: str
    origin_month: date
    horizon: int
    target_month: date
    p10: float
    p50: float
    p90: float
    spike_prob: float
    alps_band: str
    anomaly_flag: bool
    anomaly_source: str | None
    data_as_of: date
    model_version: str
    is_demo: bool


class ForecastsOut(BaseModel):
    iso3: str
    commodity: str
    currency: str | None
    unit: str | None
    last_price: float | None
    last_month: date | None
    forecasts: list[ForecastOut]


class ExplanationOut(BaseModel):
    forecast_id: int
    shap: dict[str, Any]
    grouped: dict[str, Any]
    narrative: str
    forecast: ForecastOut


class DriverPoint(BaseModel):
    month: date
    values: dict[str, float | None]


class DriversOut(BaseModel):
    iso3: str
    country: str
    sources: dict[str, Any]
    is_demo: bool
    points: list[DriverPoint]
    spike_drivers: dict[str, dict[str, float]]


class ModelSummary(BaseModel):
    version: str
    name: str
    is_active: bool
    is_demo: bool
    created_at: datetime
    point_model: str | None
    data_hash: str
    holdout: dict[str, Any]


class ModelMetricsOut(BaseModel):
    version: str
    is_active: bool
    is_demo: bool
    config: dict[str, Any]
    metrics: dict[str, Any]
    calibration: dict[str, Any]
    global_importance: dict[str, Any]


class IngestionRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    source: str
    started_at: datetime
    finished_at: datetime | None
    status: str
    rows: int
    error: str | None
    details: dict[str, Any]


class SourceFreshness(BaseModel):
    source: str
    last_success: datetime | None
    last_status: str | None
    last_run: datetime | None


class CoverageCell(BaseModel):
    iso3: str
    commodity: str
    months: int
    first_month: date | None
    last_month: date | None
    qualifies: bool


class DataStatusOut(BaseModel):
    demo_mode: bool
    data_is_demo: bool
    latest_month: date | None
    runs: list[IngestionRunOut]
    freshness: list[SourceFreshness]
    coverage: list[CoverageCell]


class IksNoteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    season: str
    sow_start: int | None
    sow_end: int | None
    harvest_start: int | None
    harvest_end: int | None
    note: str
    source: str
    credit: str


class CalendarMonth(BaseModel):
    month: int
    sowing: list[str]
    harvest: list[str]
    lean_season: bool


class IksOut(BaseModel):
    iso3: str
    country: str
    notes: list[IksNoteOut]
    calendar: list[CalendarMonth]
    disclaimer: str


class SummaryOut(BaseModel):
    """Public headline numbers for the landing page (no sign-in needed)."""

    countries: int
    commodities: int
    latest_month: date | None
    data_is_demo: bool
    demo_mode: bool
    model_version: str | None
    mase_h1: float | None
    mase_h1_seasonal_naive: float | None
    spike_roc_auc: float | None
