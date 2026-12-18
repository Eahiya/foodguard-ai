"""Lookups shared by several services."""

from __future__ import annotations

from datetime import date

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.db.models import Commodity, Country, Forecast, ModelVersion

# A series whose last data is this many months older than the newest data in the model is
# out of date: WFP stopped reporting it, so its forecast says nothing about now.
STALE_MONTHS = 6


def add_months(d: date, months: int) -> date:
    """Same day-of-month ``months`` later (dates here are mid-month, so always valid)."""
    total = d.year * 12 + d.month - 1 + months
    return date(total // 12, total % 12 + 1, d.day)


def parse_month(value: str | None) -> date | None:
    """'2026-11' (or '2026-11-15') to the mid-month date used in the tables."""
    if not value:
        return None
    try:
        year, month = (int(p) for p in value.split("-")[:2])
        return date(year, month, 15)
    except ValueError as exc:
        raise AppError("invalid_month", "Month must look like YYYY-MM", 422) from exc


async def get_country(session: AsyncSession, iso3: str) -> Country:
    country = await session.get(Country, iso3.upper())
    if country is None:
        raise AppError("not_found", f"Unknown country {iso3!r}", 404)
    return country


async def check_commodity(session: AsyncSession, code: str) -> Commodity:
    commodity = await session.get(Commodity, code)
    if commodity is None:
        raise AppError("not_found", f"Unknown commodity {code!r}", 404)
    return commodity


async def active_version(session: AsyncSession) -> ModelVersion | None:
    return await session.scalar(select(ModelVersion).where(ModelVersion.is_active))


async def version_by_name(session: AsyncSession, version: str | None) -> ModelVersion | None:
    """The named version, or the active one when ``version`` is None."""
    if version is None:
        return await active_version(session)
    row = await session.scalar(select(ModelVersion).where(ModelVersion.version == version))
    if row is None:
        raise AppError("not_found", f"Unknown model version {version!r}", 404)
    return row


async def current_from(session: AsyncSession, mv: ModelVersion) -> date | None:
    """Oldest forecast origin still counted as current for this model version; forecasts
    from earlier origins are out of date (see STALE_MONTHS)."""
    newest = await session.scalar(
        select(func.max(Forecast.origin_month)).where(Forecast.model_version_id == mv.id)
    )
    return add_months(newest, -STALE_MONTHS) if newest else None
