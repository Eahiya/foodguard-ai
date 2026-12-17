"""Anticipatory-action triggers, evaluated on the append-only forecast archive.

A trigger is met when the spike probability at its horizon has been at or above its
threshold in the last ``consecutive`` published forecasts (one per origin month; when a
month was published more than once, the latest publication counts). It is on "watch"
when the latest forecast crosses the threshold but the run is still too short, or
crosses the optional watch threshold.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.db.models import ActionTrigger, Country, ForecastArchive, User
from app.schemas.triggers import TriggerIn, TriggerUpdate
from app.services.common import check_commodity, get_country
from app.services.replays import _mode

HISTORY = 24


@dataclass(frozen=True)
class Point:
    origin_month: date
    target_month: date
    spike_prob: float
    model_version: str


def evaluate(
    points: Sequence[Point], threshold: float, watch: float | None, consecutive: int
) -> dict[str, Any]:
    """Status of one trigger from its forecasts, oldest first (pure)."""
    history: list[dict[str, Any]] = []
    streak = 0
    met_since: date | None = None
    for p in points:
        streak = streak + 1 if p.spike_prob >= threshold else 0
        met = streak >= consecutive
        if met and streak == consecutive:
            met_since = p.origin_month
        elif not met:
            met_since = None
        history.append({**p.__dict__, "met": met})
    if not points:
        status = "no_data"
    elif history[-1]["met"]:
        status = "met"
    elif streak > 0 or (watch is not None and points[-1].spike_prob >= watch):
        status = "watch"
    else:
        status = "not_met"
    return {
        "status": status,
        "streak": streak,
        "met_since": met_since,
        "latest": history[-1] if history else None,
        "history": history[-HISTORY:],
    }


async def _points(session: AsyncSession, demo: bool, t: ActionTrigger) -> list[Point]:
    rows = (
        await session.execute(
            select(ForecastArchive)
            .where(
                ForecastArchive.is_demo == demo,
                ForecastArchive.iso3 == t.iso3,
                ForecastArchive.commodity == t.commodity,
                ForecastArchive.horizon == t.horizon,
            )
            .order_by(ForecastArchive.origin_month, ForecastArchive.published_at)
        )
    ).scalars()
    latest: dict[date, Point] = {}
    for r in rows:  # later publications of the same origin month replace earlier ones
        latest[r.origin_month] = Point(
            r.origin_month, r.target_month, r.spike_prob, r.model_version
        )
    return [latest[m] for m in sorted(latest)]


async def list_triggers(session: AsyncSession, iso3: str | None = None) -> dict[str, Any]:
    demo = await _mode(session)
    query = (
        select(ActionTrigger, Country.name)
        .join(Country, Country.iso3 == ActionTrigger.iso3)
        .order_by(ActionTrigger.iso3, ActionTrigger.commodity, ActionTrigger.id)
        .execution_options(populate_existing=True)
    )
    if iso3:
        query = query.where(ActionTrigger.iso3 == iso3.upper())
    items = []
    for t, country in (await session.execute(query)).all():
        state = evaluate(
            await _points(session, demo, t), t.threshold, t.watch_threshold, t.consecutive
        )
        if not t.is_active:
            state["status"] = "inactive"
        items.append(
            {
                "id": t.id,
                "name": t.name,
                "iso3": t.iso3,
                "country": country,
                "commodity": t.commodity,
                "horizon": t.horizon,
                "threshold": t.threshold,
                "watch_threshold": t.watch_threshold,
                "consecutive": t.consecutive,
                "action": t.action,
                "is_active": t.is_active,
                "created_at": t.created_at,
                **state,
            }
        )
    order = {"met": 0, "watch": 1, "not_met": 2, "no_data": 3, "inactive": 4}
    items.sort(key=lambda i: order[i["status"]])
    return {"is_demo": demo, "items": items}


async def create(session: AsyncSession, user: User, body: TriggerIn) -> ActionTrigger:
    iso3 = body.iso3.upper()
    await get_country(session, iso3)
    await check_commodity(session, body.commodity)
    t = ActionTrigger(created_by=user.id, **(body.model_dump() | {"iso3": iso3}))
    session.add(t)
    await session.flush()
    return t


async def get(session: AsyncSession, trigger_id: int) -> ActionTrigger:
    t = await session.get(ActionTrigger, trigger_id)
    if t is None:
        raise AppError("not_found", "Trigger not found", 404)
    return t


async def update(session: AsyncSession, trigger_id: int, body: TriggerUpdate) -> ActionTrigger:
    t = await get(session, trigger_id)
    changes = body.model_dump(exclude_unset=True)
    for key in ("name", "threshold", "consecutive", "action", "is_active"):
        if key in changes and changes[key] is None:
            del changes[key]
    for key, value in changes.items():
        setattr(t, key, value)
    if t.watch_threshold is not None and t.watch_threshold > t.threshold:
        raise AppError("validation_error", "watch_threshold must not exceed threshold", 422)
    await session.flush()
    return t
