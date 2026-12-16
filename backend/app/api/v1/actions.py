"""Analyst and admin actions: what-if, alerts, exports, reports and model promotion."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path, Query, Request, Response
from sqlalchemy import select

from app.api.deps import Admin, Analyst, SessionDep, Viewer, client_ip
from app.core import cache
from app.core.ratelimit import limiter, whatif_limit
from app.db.models import AlertRule
from app.schemas.alerts import (
    AlertOut,
    AlertRuleIn,
    AlertRuleOut,
    AlertRuleUpdate,
    AlertsPage,
    RuleCreated,
)
from app.schemas.common import Message, PageParams
from app.schemas.data import ModelSummary
from app.schemas.whatif import WhatIfRequest, WhatIfResponse
from app.services import alerts, audit, models, reports, whatif

router = APIRouter()

Iso3 = Annotated[str, Path(pattern=r"^[A-Za-z]{3}$")]


@router.post("/whatif", response_model=WhatIfResponse, tags=["what-if"])
@limiter.limit(whatif_limit)
async def run_whatif(
    request: Request, body: WhatIfRequest, user: Analyst, session: SessionDep
) -> WhatIfResponse:
    """Re-score a series' latest forecast with adjusted drivers (fuel, FX, rainfall,
    world price); returns baseline and scenario with SHAP explanations."""
    return await whatif.run(session, body)


# --- Alerts ------------------------------------------------------------------------------


@router.get("/alerts", response_model=AlertsPage, tags=["alerts"])
async def list_alerts(
    user: Analyst,
    session: SessionDep,
    page: Annotated[PageParams, Depends()],
    unread_only: bool = False,
) -> AlertsPage:
    """Your in-app alerts, newest first, with the unread count."""
    items, total, unread = await alerts.list_alerts(
        session, user, unread_only, page.limit, page.offset
    )
    return AlertsPage(
        items=[AlertOut.model_validate(a) for a in items],
        total=total,
        unread=unread,
        limit=page.limit,
        offset=page.offset,
    )


@router.post("/alerts/{alert_id}/read", response_model=Message, tags=["alerts"])
async def read_alert(
    alert_id: Annotated[int, Path(ge=1)], user: Analyst, session: SessionDep
) -> Message:
    await alerts.mark_read(session, user, alert_id)
    return Message(message="marked as read")


@router.post("/alerts/read-all", response_model=Message, tags=["alerts"])
async def read_all(user: Analyst, session: SessionDep) -> Message:
    n = await alerts.mark_read(session, user, None)
    return Message(message=f"{n} marked as read")


@router.get("/alert-rules", response_model=list[AlertRuleOut], tags=["alerts"])
async def list_rules(user: Analyst, session: SessionDep) -> list[AlertRuleOut]:
    rows = await session.scalars(
        select(AlertRule).where(AlertRule.user_id == user.id).order_by(AlertRule.id)
    )
    return [AlertRuleOut.model_validate(r) for r in rows]


@router.post("/alert-rules", response_model=RuleCreated, status_code=201, tags=["alerts"])
async def create_rule(body: AlertRuleIn, user: Analyst, session: SessionDep) -> RuleCreated:
    """Create a rule; it is checked at once against the current forecasts."""
    rule = await alerts.create_rule(session, user, body)
    new = await alerts.evaluate(session, [rule.id]) if rule.is_active else 0
    await session.refresh(rule)
    return RuleCreated(**AlertRuleOut.model_validate(rule).model_dump(), new_alerts=new)


@router.patch("/alert-rules/{rule_id}", response_model=AlertRuleOut, tags=["alerts"])
async def update_rule(
    rule_id: Annotated[int, Path(ge=1)], body: AlertRuleUpdate, user: Analyst, session: SessionDep
) -> AlertRuleOut:
    rule = await alerts.update_rule(session, user, rule_id, body)
    if rule.is_active:
        await alerts.evaluate(session, [rule.id])
        await session.refresh(rule)
    return AlertRuleOut.model_validate(rule)


@router.delete("/alert-rules/{rule_id}", status_code=204, tags=["alerts"])
async def delete_rule(
    rule_id: Annotated[int, Path(ge=1)], user: Analyst, session: SessionDep
) -> Response:
    await alerts.delete_rule(session, user, rule_id)
    return Response(status_code=204)


# --- Reports and export ------------------------------------------------------------------


@router.get("/reports/{iso3}.pdf", tags=["reports"], response_class=Response)
async def country_report(
    iso3: Iso3,
    user: Viewer,
    session: SessionDep,
    commodity: Annotated[str, Query(pattern=r"^[a-z_]{2,32}$")],
) -> Response:
    """Country brief PDF: price chart, forecast table, narrative, model version, data
    freshness and source attributions."""
    pdf = await reports.country_brief(session, iso3, commodity)
    name = f"foodguard-{iso3.upper()}-{commodity}.pdf"
    return Response(
        pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@router.get("/export/forecasts.csv", tags=["reports"], response_class=Response)
async def export_csv(
    user: Analyst,
    session: SessionDep,
    iso3: Annotated[str | None, Query(pattern=r"^[A-Za-z]{3}$")] = None,
    commodity: Annotated[str | None, Query(pattern=r"^[a-z_]{2,32}$")] = None,
    horizon: Annotated[int | None, Query(ge=1, le=3)] = None,
    min_spike: Annotated[float | None, Query(ge=0, le=1)] = None,
    version: Annotated[str | None, Query(max_length=64)] = None,
) -> Response:
    """Forecasts as CSV, filtered by country, commodity, horizon and minimum spike risk."""
    body = await reports.forecasts_csv(session, iso3, commodity, horizon, min_spike, version)
    return Response(
        body,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="foodguard-forecasts.csv"'},
    )


# --- Models ------------------------------------------------------------------------------


@router.post("/models/{version}/promote", response_model=ModelSummary, tags=["data"])
async def promote(
    version: Annotated[str, Path(max_length=64)],
    admin: Admin,
    session: SessionDep,
    request: Request,
) -> Any:
    """Make a model version the active one (audited). Clears the response cache and
    re-checks alert rules against the newly active forecasts."""
    previous = await models.active_version(session)
    mv = await models.promote(session, version)
    await audit.record(
        session,
        user_id=admin.id,
        action="model.promote",
        target=f"model:{mv.version}",
        details={"previous": previous.version if previous else None},
        ip=client_ip(request),
    )
    await cache.invalidate()
    await alerts.evaluate(session)
    summary = next(m for m in await models.list_models(session) if m.version == mv.version)
    return summary
