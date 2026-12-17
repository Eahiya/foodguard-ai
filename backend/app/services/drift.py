"""Data drift of the current build's features (see ``foodguard_ml.evaluation.drift``)."""

from __future__ import annotations

import pandas as pd
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import FeaturesMonthly, PanelMonthly
from app.schemas.data import DriftOut
from foodguard_ml import config as ml_config
from foodguard_ml.evaluation.drift import drift_report


async def drift(session: AsyncSession) -> DriftOut:
    rows = (
        await session.execute(
            select(FeaturesMonthly.month, FeaturesMonthly.features).where(
                FeaturesMonthly.feature_set == ml_config.FEATURE_SET
            )
        )
    ).all()
    frame = pd.DataFrame([{"month": m, **f} for m, f in rows])
    if frame.empty:
        frame = pd.DataFrame({"month": pd.Series(dtype="datetime64[ns]")})
    demo = bool(await session.scalar(select(PanelMonthly.is_demo).limit(1)))
    report = drift_report(frame)
    return DriftOut.model_validate({"is_demo": demo, **report})
