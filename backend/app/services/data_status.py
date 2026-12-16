"""Ingestion runs, freshness per source, coverage matrix; IKS crop calendars."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.models import IksNote, IngestionRun, PanelMonthly
from app.schemas.data import (
    CalendarMonth,
    DataStatusOut,
    IksNoteOut,
    IksOut,
    IngestionRunOut,
    SourceFreshness,
)
from app.services.common import get_country
from app.services.reference import coverage
from foodguard_ml import config as ml_config

IKS_DISCLAIMER = (
    "Indigenous and local knowledge is shown as seasonal context only. Calendars are "
    "approximate (general agricultural calendars); refine them with local sources."
)


async def status(session: AsyncSession, runs_limit: int = 50) -> DataStatusOut:
    runs = await session.scalars(
        select(IngestionRun).order_by(IngestionRun.started_at.desc()).limit(runs_limit)
    )
    freshness = []
    sources = await session.scalars(select(IngestionRun.source).distinct())
    for source in sorted(sources):
        last = await session.scalar(
            select(IngestionRun)
            .where(IngestionRun.source == source)
            .order_by(IngestionRun.started_at.desc())
            .limit(1)
        )
        ok = await session.scalar(
            select(func.max(IngestionRun.finished_at)).where(
                IngestionRun.source == source, IngestionRun.status == "success"
            )
        )
        freshness.append(
            SourceFreshness(
                source=source,
                last_success=ok,
                last_status=last.status if last else None,
                last_run=last.started_at if last else None,
            )
        )
    latest, demo = (
        await session.execute(
            select(func.max(PanelMonthly.month), func.bool_or(PanelMonthly.is_demo))
        )
    ).one()
    return DataStatusOut(
        demo_mode=get_settings().demo_mode,
        data_is_demo=bool(demo),
        latest_month=latest,
        runs=[IngestionRunOut.model_validate(r) for r in runs],
        freshness=freshness,
        coverage=await coverage(session),
    )


def _months(start: int | None, end: int | None) -> set[int]:
    """Months from start to end inclusive, wrapping over the new year."""
    if start is None or end is None:
        return set()
    out, m = {start}, start
    while m != end:
        m = m % 12 + 1
        out.add(m)
    return out


async def iks(session: AsyncSession, iso3: str) -> IksOut:
    country = await get_country(session, iso3)
    notes = list(
        await session.scalars(
            select(IksNote).where(IksNote.iso3 == country.iso3).order_by(IksNote.id)
        )
    )
    lean = set(ml_config.LEAN_SEASON_MONTHS.get(country.iso3, ()))
    calendar = [
        CalendarMonth(
            month=m,
            sowing=[n.season for n in notes if m in _months(n.sow_start, n.sow_end)],
            harvest=[n.season for n in notes if m in _months(n.harvest_start, n.harvest_end)],
            lean_season=m in lean,
        )
        for m in range(1, 13)
    ]
    return IksOut(
        iso3=country.iso3,
        country=country.name,
        notes=[IksNoteOut.model_validate(n) for n in notes],
        calendar=calendar,
        disclaimer=IKS_DISCLAIMER,
    )
