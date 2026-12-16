"""Admin: users, roles and the audit log."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, select

from app.api.deps import Admin, SessionDep, client_ip
from app.core.errors import AppError
from app.db.models import AuditLog, User
from app.schemas.auth import AuditLogOut, UserOut, UserUpdate
from app.schemas.common import Page, PageParams
from app.services import audit
from app.services import auth as auth_service

router = APIRouter(tags=["admin"])


@router.get("/users", response_model=Page[UserOut])
async def list_users(
    admin: Admin,
    session: SessionDep,
    page: Annotated[PageParams, Depends()],
    q: Annotated[str | None, Query(max_length=100)] = None,
) -> Page[UserOut]:
    """All accounts, newest first; ``q`` filters by email or name."""
    stmt = select(User)
    if q:
        like = f"%{q.lower()}%"
        stmt = stmt.where(func.lower(User.email).like(like) | func.lower(User.full_name).like(like))
    total = await session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = await session.scalars(
        stmt.order_by(User.id.desc()).limit(page.limit).offset(page.offset)
    )
    return Page(
        items=[UserOut.model_validate(u) for u in rows],
        total=total,
        limit=page.limit,
        offset=page.offset,
    )


@router.patch("/users/{user_id}", response_model=UserOut)
async def update_user(
    user_id: int, body: UserUpdate, admin: Admin, session: SessionDep, request: Request
) -> UserOut:
    """Change a user's role, name or active flag. Admins can't demote or disable
    themselves, so the system always keeps at least one admin who can sign in."""
    user = await session.get(User, user_id)
    if user is None:
        raise AppError("not_found", "User not found", 404)
    changes = body.model_dump(exclude_unset=True, exclude_none=True)
    if user.id == admin.id and (
        changes.get("role", "admin") != "admin" or changes.get("is_active", True) is False
    ):
        raise AppError("cannot_change_self", "You can't demote or disable your own account", 409)
    before = {k: getattr(user, k) for k in changes}
    for key, value in changes.items():
        setattr(user, key, value)
    if changes.get("is_active") is False or "role" in changes:
        # Sessions carry the role; force a fresh sign-in after a change.
        await auth_service.revoke_all(session, user.id)
    await audit.record(
        session,
        user_id=admin.id,
        action="user.update",
        target=f"user:{user.id}",
        details={"before": before, "after": changes},
        ip=client_ip(request),
    )
    await session.refresh(user)
    return UserOut.model_validate(user)


@router.get("/audit-log", response_model=Page[AuditLogOut])
async def audit_log(
    admin: Admin,
    session: SessionDep,
    page: Annotated[PageParams, Depends()],
    action: Annotated[str | None, Query(max_length=64)] = None,
) -> Page[AuditLogOut]:
    """Recorded admin actions, newest first; ``action`` filters by prefix (e.g. "job.")."""
    stmt = select(AuditLog, User.email).outerjoin(User, User.id == AuditLog.user_id)
    count = select(func.count(AuditLog.id))
    if action:
        stmt = stmt.where(AuditLog.action.startswith(action))
        count = count.where(AuditLog.action.startswith(action))
    total = await session.scalar(count) or 0
    rows = await session.execute(
        stmt.order_by(AuditLog.id.desc()).limit(page.limit).offset(page.offset)
    )
    items = []
    for log, email in rows:
        out = AuditLogOut.model_validate(log)
        out.user_email = email
        items.append(out)
    return Page(items=items, total=total, limit=page.limit, offset=page.offset)
