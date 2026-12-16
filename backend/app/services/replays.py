"""Crisis replay: real Alert/Crisis episodes and how early the back-test warned.

The rows come from ``pipeline evaluate`` (``foodguard_ml.evaluation.replay``). Which mode
is shown follows the active model (Demo Mode or real data), so the replay always matches
the forecasts on the other pages.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.db.models import Country, PanelMonthly, ReplayEpisode
from app.schemas.data import (
    ReplayEpisodeDetail,
    ReplayEpisodeOut,
    ReplayPathPoint,
    ReplayShock,
    ReplayShockSummary,
    ReplaysOut,
)
from app.services.common import active_version
from foodguard_ml import config as ml_config
from foodguard_ml.evaluation.replay import WARNING_LEADS


async def _mode(session: AsyncSession) -> bool:
    mv = await active_version(session)
    return mv.is_demo if mv is not None else get_settings().demo_mode


def _episode(row: ReplayEpisode, country: str) -> dict[str, Any]:
    return {
        "id": row.id,
        "iso3": row.iso3,
        "country": country,
        "commodity": row.commodity,
        "onset_month": row.onset_month,
        "end_month": row.end_month,
        "duration_months": row.duration_months,
        "peak_band": row.peak_band,
        "warned": row.warned,
        "lead_months": row.lead_months,
        "max_prob_before": row.max_prob_before,
        "shocks": [ReplayShock(**s) for s in row.shocks or []],
    }


async def list_replays(
    session: AsyncSession,
    iso3: str | None = None,
    commodity: str | None = None,
    since: date | None = None,
) -> ReplaysOut:
    """Episodes of the current mode (newest first), with headline counts.

    Filters narrow the list; the headline counts always describe the filtered list.
    """
    demo = await _mode(session)
    query = (
        select(ReplayEpisode, Country.name)
        .join(Country, Country.iso3 == ReplayEpisode.iso3)
        .where(ReplayEpisode.is_demo == demo)
        .order_by(ReplayEpisode.onset_month.desc(), ReplayEpisode.iso3, ReplayEpisode.commodity)
    )
    if iso3:
        query = query.where(ReplayEpisode.iso3 == iso3.upper())
    if commodity:
        query = query.where(ReplayEpisode.commodity == commodity)
    if since:
        query = query.where(ReplayEpisode.onset_month >= since)
    rows = (await session.execute(query)).all()
    items = [ReplayEpisodeOut(**_episode(r, name)) for r, name in rows]
    warned = sum(i.warned for i in items)
    leads = {str(k): sum(i.lead_months == k for i in items) for k in (0, *sorted(WARNING_LEADS))}
    shocks: dict[str, ReplayShockSummary] = {}
    for i in items:
        for s in i.shocks:
            agg = shocks.setdefault(
                s.key, ReplayShockSummary(**s.model_dump(), episodes=0, warned=0)
            )
            agg.episodes += 1
            agg.warned += int(i.warned)
    first = rows[0][0] if rows else None
    return ReplaysOut(
        is_demo=demo,
        evaluated_at=first.evaluated_at if first else None,
        data_hash=first.data_hash if first else None,
        threshold=ml_config.SPIKE_THRESHOLD,
        episodes=len(items),
        warned=warned,
        warned_share=warned / len(items) if items else None,
        lead_counts=leads,
        shocks=sorted(shocks.values(), key=lambda s: (s.start, s.key)),
        items=items,
    )


async def replay_detail(session: AsyncSession, episode_id: int) -> ReplayEpisodeDetail:
    """One episode with its month-by-month path (probability, band and price)."""
    row = await session.get(ReplayEpisode, episode_id)
    if row is None or row.is_demo != await _mode(session):
        raise AppError("not_found", f"Unknown episode {episode_id}", 404)
    country = await session.get(Country, row.iso3)
    assert country is not None
    # Prices in the path are in the models' currency and unit: those of the panel.
    panel = await session.scalar(
        select(PanelMonthly)
        .where(
            (PanelMonthly.iso3 == row.iso3)
            & (PanelMonthly.commodity == row.commodity)
            & (PanelMonthly.is_demo == row.is_demo)
        )
        .order_by(PanelMonthly.month.desc())
        .limit(1)
    )
    usd = ml_config.PRICE_CURRENCY == "usd"
    bands = ml_config.ALPS_BAND_NAMES
    path = [
        ReplayPathPoint(
            month=p["month"],
            offset=p["offset"],
            prob=p.get("prob"),
            band=bands[p["band"]] if p.get("band") is not None else None,
            price=p.get("price"),
        )
        for p in row.path
    ]
    return ReplayEpisodeDetail(
        **_episode(row, country.name),
        unit=panel.unit if panel else "",
        currency="USD" if usd else (panel.currency if panel else None),
        path=path,
    )
