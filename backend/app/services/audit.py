"""Audit log: every admin action (role change, promote, job trigger, ...) is recorded."""

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import AuditLog


async def record(
    session: AsyncSession,
    *,
    user_id: int | None,
    action: str,
    target: str = "",
    details: dict[str, Any] | None = None,
    ip: str | None = None,
    commit: bool = True,
) -> AuditLog:
    """Add one audit row (committed unless ``commit`` is false)."""
    row = AuditLog(user_id=user_id, action=action, target=target, details=details or {}, ip=ip)
    session.add(row)
    if commit:
        await session.commit()
    return row
