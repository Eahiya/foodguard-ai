"""Feedback on forecasts: any signed-in user gives it; analysts read and resolve it."""

from typing import Annotated, Any

from fastapi import APIRouter, Path, Query, Request

from app.api.deps import Analyst, SessionDep, Viewer, client_ip
from app.core.errors import AppError
from app.schemas.feedback import FeedbackIn, FeedbackListOut, FeedbackOut, FeedbackUpdate
from app.services import audit, feedback
from app.services.auth import is_guest

router = APIRouter(tags=["feedback"])


@router.post("/feedback", status_code=201, response_model=FeedbackOut)
async def give_feedback(body: FeedbackIn, user: Viewer, session: SessionDep) -> Any:
    """Say whether a published forecast was useful, too high, too low, missing context or
    built on a data problem, with an optional comment (up to 1,000 characters)."""
    if is_guest(user):
        raise AppError("guest_read_only", "Sign up or sign in to send feedback", 403)
    fb = await feedback.create(session, user, body)
    await session.commit()
    listed = await feedback.list_feedback(session, user, fb.iso3, fb.commodity)
    return next(i for i in listed["items"] if i["id"] == fb.id)


@router.get("/feedback", response_model=FeedbackListOut)
async def list_feedback(
    user: Analyst,
    session: SessionDep,
    iso3: Annotated[str | None, Query(pattern=r"^[A-Za-z]{3}$")] = None,
    commodity: Annotated[str | None, Query(pattern=r"^[a-z_]{2,32}$")] = None,
    include_resolved: bool = True,
) -> Any:
    """Feedback, newest first (up to 200), with counts per verdict (analyst or admin)."""
    return await feedback.list_feedback(session, user, iso3, commodity, include_resolved)


@router.patch("/feedback/{feedback_id}", response_model=FeedbackOut)
async def resolve_feedback(
    feedback_id: Annotated[int, Path(ge=1)],
    body: FeedbackUpdate,
    user: Analyst,
    session: SessionDep,
    request: Request,
) -> Any:
    """Mark feedback as dealt with, or reopen it (analyst or admin; audited)."""
    fb = await feedback.get(session, feedback_id)
    fb.resolved = body.resolved
    await audit.record(
        session,
        user_id=user.id,
        action="feedback.resolve" if body.resolved else "feedback.reopen",
        target=f"feedback:{fb.id}",
        details={"resolved": body.resolved},
        ip=client_ip(request),
    )
    listed = await feedback.list_feedback(session, user, fb.iso3, fb.commodity)
    return next(i for i in listed["items"] if i["id"] == feedback_id)
