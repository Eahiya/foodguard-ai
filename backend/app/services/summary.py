"""Public headline numbers for the landing page."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.models import PanelMonthly
from app.schemas.data import SummaryOut
from app.services.common import active_version
from app.services.models import holdout_summary


async def summary(session: AsyncSession) -> SummaryOut:
    countries, commodities, latest, demo = (
        await session.execute(
            select(
                func.count(func.distinct(PanelMonthly.iso3)),
                func.count(func.distinct(PanelMonthly.commodity)),
                func.max(PanelMonthly.month),
                func.bool_or(PanelMonthly.is_demo),
            )
        )
    ).one()
    mv = await active_version(session)
    head = holdout_summary(mv) if mv else {}
    h1 = head.get("h1", {})
    return SummaryOut(
        countries=countries or 0,
        commodities=commodities or 0,
        latest_month=latest,
        data_is_demo=bool(demo),
        demo_mode=get_settings().demo_mode,
        model_version=mv.version if mv else None,
        mase_h1=h1.get("mase"),
        mase_h1_seasonal_naive=h1.get("mase_seasonal_naive"),
        spike_roc_auc=head.get("spike", {}).get("roc_auc"),
    )
