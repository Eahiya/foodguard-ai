"""Map overview, price series, forecasts, explanations and drivers."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

import numpy as np
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.db.models import (
    Country,
    DriversMonthly,
    Explanation,
    FeaturesMonthly,
    Forecast,
    ModelVersion,
    PanelMonthly,
)
from app.schemas.data import (
    DriverPoint,
    DriversOut,
    ExplanationOut,
    ForecastOut,
    ForecastsOut,
    OverviewItem,
    OverviewOut,
    SeriesOut,
    SeriesPoint,
)
from app.services.common import (
    active_version,
    add_months,
    check_commodity,
    current_from,
    get_country,
    version_by_name,
)
from foodguard_ml.labels.alps import alps_band, band_name


def forecast_out(f: Forecast, mv: ModelVersion, current: date | None = None) -> ForecastOut:
    return ForecastOut(
        id=f.id,
        iso3=f.iso3,
        commodity=f.commodity,
        origin_month=f.origin_month,
        horizon=f.horizon,
        target_month=add_months(f.origin_month, f.horizon),
        p10=f.p10,
        p50=f.p50,
        p90=f.p90,
        spike_prob=f.spike_prob,
        alps_band=f.alps_band,
        anomaly_flag=f.anomaly_flag,
        anomaly_source=f.anomaly_source,
        data_as_of=f.data_as_of,
        model_version=mv.version,
        is_demo=mv.is_demo,
        stale=current is not None and f.origin_month < current,
    )


async def overview(
    session: AsyncSession, commodity: str, month: date | None, horizon: int
) -> OverviewOut:
    """Spike probability and ALPS band per country for the map (active model)."""
    await check_commodity(session, commodity)
    mv = await active_version(session)
    if mv is None:
        return OverviewOut(
            commodity=commodity,
            horizon=horizon,
            month=month,
            model_version=None,
            is_demo=False,
            items=[],
            available_months=[],
        )
    base = select(Forecast).where(
        Forecast.model_version_id == mv.id,
        Forecast.commodity == commodity,
        Forecast.horizon == horizon,
    )
    months = sorted(
        set(await session.scalars(base.with_only_columns(Forecast.origin_month).distinct())),
        reverse=True,
    )
    stmt = base.add_columns(Country).join(Country, Country.iso3 == Forecast.iso3)
    if month is not None:
        stmt = stmt.where(Forecast.origin_month == month)
    # Latest origin per country (series can end in different months).
    latest: dict[str, tuple[Forecast, Country]] = {}
    for f, c in await session.execute(stmt.order_by(Forecast.origin_month)):
        latest[f.iso3] = (f, c)
    current = await current_from(session, mv) if month is None else None
    items = [
        OverviewItem(
            iso3=c.iso3,
            name=c.name,
            region=c.region,
            m49=c.m49,
            lat=c.lat,
            lon=c.lon,
            forecast_id=f.id,
            spike_prob=f.spike_prob,
            alps_band=f.alps_band,
            p50=f.p50,
            anomaly_flag=f.anomaly_flag,
            origin_month=f.origin_month,
            data_as_of=f.data_as_of,
            stale=current is not None and f.origin_month < current,
        )
        # Current forecasts first, riskiest first.
        for f, c in sorted(
            latest.values(),
            key=lambda fc: (
                current is not None and fc[0].origin_month < current,
                -fc[0].spike_prob,
            ),
        )
    ]
    return OverviewOut(
        commodity=commodity,
        horizon=horizon,
        month=month,
        model_version=mv.version,
        is_demo=mv.is_demo,
        items=items,
        available_months=months,
    )


async def series(
    session: AsyncSession, iso3: str, commodity: str, start: date | None = None
) -> SeriesOut:
    """Monthly price (local and USD) with the ALPS value and band at each month."""
    country = await get_country(session, iso3)
    await check_commodity(session, commodity)
    stmt = (
        select(PanelMonthly, FeaturesMonthly.features["alps_now"].astext)
        .outerjoin(
            FeaturesMonthly,
            (FeaturesMonthly.iso3 == PanelMonthly.iso3)
            & (FeaturesMonthly.commodity == PanelMonthly.commodity)
            & (FeaturesMonthly.month == PanelMonthly.month),
        )
        .where(PanelMonthly.iso3 == country.iso3, PanelMonthly.commodity == commodity)
        .order_by(PanelMonthly.month)
    )
    if start is not None:
        stmt = stmt.where(PanelMonthly.month >= start)
    rows: list[tuple[PanelMonthly, str | None]] = [(p, a) for p, a in await session.execute(stmt)]
    if not rows:
        raise AppError("not_found", f"No {commodity} prices for {country.iso3}", 404)
    alps = np.array([float(a) if a not in (None, "null") else np.nan for _, a in rows])
    bands = alps_band(alps)
    points = [
        SeriesPoint(
            month=p.month,
            price_local=p.price_local,
            price_usd=p.price_usd,
            imputed=p.imputed,
            alps=None if np.isnan(alps[i]) else round(float(alps[i]), 4),
            alps_band=(band_name(bands[i]) or "").lower() or None,
        )
        for i, (p, _) in enumerate(rows)
    ]
    last = rows[-1][0]
    return SeriesOut(
        iso3=country.iso3,
        country=country.name,
        commodity=commodity,
        currency=last.currency,
        unit=last.unit,
        source=last.source,
        is_demo=last.is_demo,
        points=points,
    )


async def forecasts(
    session: AsyncSession, iso3: str, commodity: str, version: str | None = None
) -> ForecastsOut:
    """Forecasts for one series from the active (or named) model version."""
    country = await get_country(session, iso3)
    await check_commodity(session, commodity)
    mv = await version_by_name(session, version)
    last = await session.scalar(
        select(PanelMonthly)
        .where(PanelMonthly.iso3 == country.iso3, PanelMonthly.commodity == commodity)
        .order_by(PanelMonthly.month.desc())
        .limit(1)
    )
    items: list[ForecastOut] = []
    if mv is not None:
        rows = await session.scalars(
            select(Forecast)
            .where(
                Forecast.model_version_id == mv.id,
                Forecast.iso3 == country.iso3,
                Forecast.commodity == commodity,
            )
            .order_by(Forecast.origin_month.desc(), Forecast.horizon)
        )
        current = await current_from(session, mv)
        items = [forecast_out(f, mv, current) for f in rows]
    return ForecastsOut(
        iso3=country.iso3,
        commodity=commodity,
        currency=last.currency if last else None,
        unit=last.unit if last else None,
        last_price=last.price_local if last else None,
        last_month=last.month if last else None,
        forecasts=items,
    )


async def explanation(session: AsyncSession, forecast_id: int) -> ExplanationOut:
    row = (
        await session.execute(
            select(Explanation, Forecast, ModelVersion)
            .join(Forecast, Forecast.id == Explanation.forecast_id)
            .join(ModelVersion, ModelVersion.id == Forecast.model_version_id)
            .where(Explanation.forecast_id == forecast_id)
        )
    ).first()
    if row is None:
        raise AppError("not_found", "No explanation for this forecast", 404)
    e, f, mv = row
    return ExplanationOut(
        forecast_id=f.id,
        shap=e.shap,
        grouped=e.grouped,
        narrative=e.narrative,
        forecast=forecast_out(f, mv),
    )


def _num(value: Any) -> float | None:
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    return out if np.isfinite(out) else None


async def drivers(session: AsyncSession, iso3: str, months: int) -> DriversOut:
    """Driver history for a country, plus the latest spike-driver families per commodity."""
    country = await get_country(session, iso3)
    rows = list(
        await session.scalars(
            select(DriversMonthly)
            .where(DriversMonthly.iso3 == country.iso3)
            .order_by(DriversMonthly.month.desc())
            .limit(months)
        )
    )
    rows.reverse()
    spike: dict[str, dict[str, float]] = {}
    mv = await active_version(session)
    if mv is not None:
        expl = await session.execute(
            select(Forecast.commodity, Explanation.grouped)
            .join(Explanation, Explanation.forecast_id == Forecast.id)
            .where(
                Forecast.model_version_id == mv.id,
                Forecast.iso3 == country.iso3,
                Forecast.horizon == 3,
            )
            .order_by(Forecast.origin_month)
        )
        for commodity, grouped in expl:
            fam = grouped.get("spike", {})
            spike[commodity] = {k: float(v) for k, v in fam.items() if _num(v) is not None}
    return DriversOut(
        iso3=country.iso3,
        country=country.name,
        sources=rows[-1].sources if rows else {},
        is_demo=bool(rows and rows[-1].is_demo),
        points=[
            DriverPoint(month=r.month, values={k: _num(v) for k, v in r.driver_values.items()})
            for r in rows
        ],
        spike_drivers=spike,
    )


@dataclass(frozen=True)
class Coverage:
    """How much real history stands behind a series' forecast (shown with every forecast)."""

    level: str  # "good" | "fair" | "thin"
    observed: int
    span: int
    missing_share: float
    first_month: date | None

    def sentence(self) -> str:
        if not self.span or self.first_month is None:
            return "Coverage: no price history."
        return (
            f"Coverage: {self.level}. {self.observed} of {self.span} months observed since "
            f"{self.first_month:%b %Y} ({self.missing_share:.0%} missing or filled in)."
        )


# Display convention, not a statistical test: "fair" is the modelling rule itself
# (config.COVERAGE: at least 60 months, at most 20 % missing); "good" asks for twice
# the history and almost no gaps. The model card explains why this is always shown.
GOOD_MIN_MONTHS = 120
GOOD_MAX_MISSING = 0.05
FAIR_MIN_MONTHS = 60
FAIR_MAX_MISSING = 0.20


def coverage_summary(points: Sequence[SeriesPoint]) -> Coverage:
    """Observed months, span and missing share of a monthly series."""
    if not points:
        return Coverage("thin", 0, 0, 1.0, None)
    first, last = points[0].month, points[-1].month
    span = (last.year - first.year) * 12 + last.month - first.month + 1
    observed = sum(1 for p in points if not p.imputed)
    missing = 1 - observed / span
    if observed >= GOOD_MIN_MONTHS and missing <= GOOD_MAX_MISSING:
        level = "good"
    elif observed >= FAIR_MIN_MONTHS and missing <= FAIR_MAX_MISSING:
        level = "fair"
    else:
        level = "thin"
    return Coverage(level, observed, span, missing, first)
