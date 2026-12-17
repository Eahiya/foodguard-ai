"""Anticipatory-action triggers: shared, audited rules with a status from the archive."""

from typing import Annotated, Any

from fastapi import APIRouter, Path, Query, Request, Response

from app.api.deps import Analyst, SessionDep, Viewer, client_ip
from app.schemas.triggers import TriggerIn, TriggersOut, TriggerUpdate
from app.services import audit, triggers

router = APIRouter(tags=["triggers"])

TriggerId = Annotated[int, Path(ge=1)]


@router.get("/triggers", response_model=TriggersOut)
async def list_triggers(
    _: Viewer,
    session: SessionDep,
    iso3: Annotated[str | None, Query(pattern=r"^[A-Za-z]{3}$")] = None,
) -> Any:
    """Every trigger with its status (met, watch, not met, no data, inactive), the run of
    consecutive forecasts above the threshold, when it was met, and the last 24 published
    forecasts it was judged on. Met triggers come first."""
    return await triggers.list_triggers(session, iso3)


def _details(t: Any) -> dict[str, Any]:
    keys = ("name", "iso3", "commodity", "horizon", "threshold", "watch_threshold")
    return {k: getattr(t, k) for k in (*keys, "consecutive", "action", "is_active")}


@router.post("/triggers", status_code=201, response_model=TriggersOut)
async def create_trigger(
    body: TriggerIn, user: Analyst, session: SessionDep, request: Request
) -> Any:
    """Add a trigger (analyst or admin; audited). Returns the trigger list for its country."""
    t = await triggers.create(session, user, body)
    await audit.record(
        session,
        user_id=user.id,
        action="trigger.create",
        target=f"trigger:{t.id}",
        details=_details(t),
        ip=client_ip(request),
    )
    return await triggers.list_triggers(session, t.iso3)


@router.patch("/triggers/{trigger_id}", response_model=TriggersOut)
async def update_trigger(
    trigger_id: TriggerId, body: TriggerUpdate, user: Analyst, session: SessionDep, request: Request
) -> Any:
    """Change a trigger's threshold, run length, action or state (analyst or admin; audited)."""
    t = await triggers.update(session, trigger_id, body)
    await audit.record(
        session,
        user_id=user.id,
        action="trigger.update",
        target=f"trigger:{t.id}",
        details=body.model_dump(exclude_unset=True),
        ip=client_ip(request),
    )
    return await triggers.list_triggers(session, t.iso3)


@router.delete("/triggers/{trigger_id}", status_code=204)
async def delete_trigger(
    trigger_id: TriggerId, user: Analyst, session: SessionDep, request: Request
) -> Response:
    """Delete a trigger (analyst or admin; audited)."""
    t = await triggers.get(session, trigger_id)
    details = _details(t)
    await session.delete(t)
    await audit.record(
        session,
        user_id=user.id,
        action="trigger.delete",
        target=f"trigger:{trigger_id}",
        details=details,
        ip=client_ip(request),
    )
    return Response(status_code=204)
