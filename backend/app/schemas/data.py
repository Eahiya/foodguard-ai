"""Response schemas for the read endpoints."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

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
    stale: bool = False  # last data more than STALE_MONTHS older than the newest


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
    stale: bool = False  # last data more than STALE_MONTHS older than the newest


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


class ReplayShock(BaseModel):
    key: str
    title: str
    start: str  # YYYY-MM


class ReplayPathPoint(BaseModel):
    month: str  # YYYY-MM
    offset: int  # months from the onset
    prob: float | None  # out-of-sample spike probability; None if not scored
    band: str | None  # ALPS band name at that month
    price: float | None


class ReplayEpisodeOut(BaseModel):
    id: int
    iso3: str
    country: str
    commodity: str
    onset_month: date
    end_month: date
    duration_months: int
    peak_band: str
    warned: bool
    lead_months: int
    max_prob_before: float
    shocks: list[ReplayShock]


class ReplayEpisodeDetail(ReplayEpisodeOut):
    unit: str
    currency: str | None
    path: list[ReplayPathPoint]


class ReplayShockSummary(ReplayShock):
    episodes: int
    warned: int


class ReplaysOut(BaseModel):
    is_demo: bool
    evaluated_at: datetime | None
    data_hash: str | None
    threshold: float
    episodes: int
    warned: int
    warned_share: float | None
    lead_counts: dict[str, int]  # "0".."3" → episodes
    shocks: list[ReplayShockSummary]
    items: list[ReplayEpisodeOut]


class TrackHorizon(BaseModel):
    horizon: int
    matured: int
    coverage_80: float | None  # share of realised prices inside the 80% interval
    mape: float | None  # mean absolute percentage error of the median, as a fraction
    beat_no_change: float | None  # share where the median beat "price stays as at origin"
    backtest_coverage_80: float | None  # the same measures in the back-test hold-out
    backtest_mape: float | None  # fraction, from the point model's hold-out MAPE


class TrackSpike(BaseModel):
    scored: int  # forecasts whose next 3 months all have an ALPS value
    brier: float | None
    backtest_brier: float | None
    warnings: int  # spike probability ≥ threshold
    warnings_followed_by_spike: int
    spikes: int
    spikes_warned: int


class TrackRecordItem(BaseModel):
    iso3: str
    country: str
    commodity: str
    model_version: str
    origin_month: date
    horizon: int
    target_month: date
    p10: float
    p50: float
    p90: float
    price_basis: str
    realised: float
    inside: bool
    abs_pct_error: float
    origin_price: float | None
    published_at: datetime


class TrackRecordOut(BaseModel):
    is_demo: bool
    threshold: float
    forecasts: int  # archived forecasts of this mode (after filters)
    matured: int  # with a realised, observed (not filled-in) price
    pending: int  # target month after the latest data
    unscored: int  # target month passed but no observed price (data gap)
    next_maturity: date | None
    first_published: datetime | None
    horizons: list[TrackHorizon]
    spike: TrackSpike
    items: list[TrackRecordItem]  # matured forecasts, latest target month first


class BasketLine(BaseModel):
    commodity: str
    quantity: float  # per month, in ``unit``
    unit: str | None
    price_month: date | None  # latest observed price
    price: float | None
    cost_now: float | None
    # forecast cost of this line: h → {"p10", "p50", "p90"}
    forecast: dict[str, dict[str, float]]
    spike_prob: float | None
    missing: str | None  # why the line could not be priced, when it could not


class BasketOut(BaseModel):
    iso3: str
    country: str
    currency: str | None
    price_basis: str
    model_version: str | None
    is_demo: bool
    data_as_of: date | None
    lines: list[BasketLine]
    cost_now: float | None
    # total by horizon ("1", "3"): p10/p50/p90 and the change of the median from now
    forecast: dict[str, dict[str, float]]
    complete: bool  # every line priced, so the totals cover the whole basket


class ExposureCommodity(BaseModel):
    commodity: str
    spike_prob: float
    alps_band: str
    origin_month: date


class ExposureCountry(BaseModel):
    iso3: str
    country: str
    exposed: bool
    max_spike_prob: float
    commodities: list[ExposureCommodity]  # those at or above the threshold
    population: int | None
    population_year: int | None
    poverty_share: float | None
    poverty_year: int | None
    people_in_poverty: int | None


class ExposureOut(BaseModel):
    horizon: int
    threshold: float
    model_version: str | None
    is_demo: bool
    data_as_of: date | None
    countries_covered: int
    countries_exposed: int
    population_covered: int
    people_exposed: int
    poor_people_exposed: int
    poverty_line: str | None
    population_source: str
    series_out_of_date: int = 0  # series left out because their data is out of date
    items: list[ExposureCountry]  # exposed first, by highest spike probability


class MarketPathPoint(BaseModel):
    month: date
    national: float | None  # national median (panel)
    p25: float | None  # spread across reporting markets
    median: float | None
    p75: float | None
    low: float | None
    high: float | None
    markets: int


class MarketRow(BaseModel):
    id: int
    name: str
    admin1: str
    lat: float | None
    lon: float | None
    latest_month: date
    price: float
    vs_national: float | None  # price / national median that month - 1
    change_3m: float | None
    months_reported: int
    months_behind: int  # months between this market's last report and the national latest
    projected: dict[str, float]  # "1"/"3" → price if it moves like the national forecast


class MarketsOut(BaseModel):
    iso3: str
    country: str
    commodity: str
    unit: str | None
    currency: str | None
    price_basis: str
    is_demo: bool
    model_version: str | None
    data_as_of: date | None
    latest_month: date | None
    national_price: float | None
    forecast_change: dict[str, float]  # national p50 change by horizon
    path: list[MarketPathPoint]
    markets: list[MarketRow]


class DriftFeature(BaseModel):
    feature: str
    family: str
    description: str
    psi: float | None
    status: str  # stable | moderate | major | not_scored
    reference_median: float | None
    recent_median: float | None
    missing_reference: float | None
    missing_recent: float | None


class DriftPeriod(BaseModel):
    start: date | None
    end: date | None
    rows: int


class DriftOut(BaseModel):
    is_demo: bool
    status: str
    reference: DriftPeriod | None
    recent: DriftPeriod | None
    counts: dict[str, int]
    features: list[DriftFeature]


class BriefLanguage(BaseModel):
    code: str
    name: str


class BriefOut(BaseModel):
    iso3: str
    lang: str
    text: str
    chars: int
    sms_parts: int
    model_version: str | None
    data_as_of: date | None
    languages: list[BriefLanguage]


class ForecastChange(BaseModel):
    iso3: str
    country: str
    commodity: str
    direction: Literal["up", "down"]
    before_model: str
    before_origin: date
    after_origin: date
    before_band: str
    after_band: str
    before_spike: float
    after_spike: float


class PriceMove(BaseModel):
    iso3: str
    country: str
    commodity: str
    month: date
    price: float
    previous_price: float
    change_pct: float
    currency: str
    unit: str
    band: str  # current 1-month risk band of the series


class DriverMove(BaseModel):
    key: str
    month: date
    value: float
    previous_value: float | None
    change_pct: float | None


class ChangesOut(BaseModel):
    is_demo: bool
    model_version: str | None
    previous_model: str | None  # newest earlier version compared with; None = first update
    data_as_of: date | None = None
    series: int = 0  # current series with a 1-month forecast
    unchanged: int = 0
    new_series: int = 0  # no earlier forecast to compare with
    forecast_changes: list[ForecastChange] = []
    price_moves: list[PriceMove] = []  # biggest move first
    drivers: list[DriverMove] = []
