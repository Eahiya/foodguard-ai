"""Feedback on published forecasts: who found a forecast useful or wrong, and why."""

from __future__ import annotations

from typing import Any, get_args

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.db.models import Country, Forecast, ForecastFeedback, ModelVersion, User
from app.schemas.feedback import FeedbackIn, Verdict

LIMIT = 200


async def create(session: AsyncSession, user: User, body: FeedbackIn) -> ForecastFeedback:
    row = (
        await session.execute(
            select(Forecast, ModelVersion.version)
            .join(ModelVersion, ModelVersion.id == Forecast.model_version_id)
            .where(Forecast.id == body.forecast_id)
        )
    ).first()
    if row is None:
        raise AppError("not_found", "Forecast not found", 404)
    fc, version = row
    fb = ForecastFeedback(
        forecast_id=fc.id,
        iso3=fc.iso3,
        commodity=fc.commodity,
        origin_month=fc.origin_month,
        horizon=fc.horizon,
        model_version=version,
        p50=fc.p50,
        spike_prob=fc.spike_prob,
        verdict=body.verdict,
        comment=body.comment.strip(),
        resolved=False,
        created_by=user.id,
    )
    session.add(fb)
    await session.flush()
    return fb


async def list_feedback(
    session: AsyncSession,
    user: User,
    iso3: str | None = None,
    commodity: str | None = None,
    include_resolved: bool = True,
) -> dict[str, Any]:
    query = (
        select(ForecastFeedback, Country.name)
        .join(Country, Country.iso3 == ForecastFeedback.iso3)
        .order_by(ForecastFeedback.created_at.desc(), ForecastFeedback.id.desc())
        .execution_options(populate_existing=True)
    )
    if iso3:
        query = query.where(ForecastFeedback.iso3 == iso3.upper())
    if commodity:
        query = query.where(ForecastFeedback.commodity == commodity)
    if not include_resolved:
        query = query.where(ForecastFeedback.resolved.is_(False))
    rows = (await session.execute(query)).all()
    counts = {v: 0 for v in get_args(Verdict)}
    for fb, _ in rows:
        counts[fb.verdict] += 1
    items = [
        {
            **{c: getattr(fb, c) for c in _FIELDS},
            "country": country,
            "mine": fb.created_by == user.id,
        }
        for fb, country in rows[:LIMIT]
    ]
    return {
        "items": items,
        "summary": [{"verdict": v, "count": n} for v, n in counts.items()],
        "open": sum(1 for fb, _ in rows if not fb.resolved),
    }


_FIELDS = (
    "id",
    "iso3",
    "commodity",
    "origin_month",
    "horizon",
    "model_version",
    "p50",
    "spike_prob",
    "verdict",
    "comment",
    "resolved",
    "created_at",
)


async def get(session: AsyncSession, feedback_id: int) -> ForecastFeedback:
    fb = await session.get(ForecastFeedback, feedback_id)
    if fb is None:
        raise AppError("not_found", "Feedback not found", 404)
    return fb
