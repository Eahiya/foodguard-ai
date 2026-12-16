"""Queue pipeline jobs and read their progress from the Celery result backend."""

from __future__ import annotations

from typing import Any

from celery.result import AsyncResult
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.db.models import AuditLog, User
from app.schemas.jobs import JobOut
from app.services import audit
from app.workers import tasks
from app.workers.celery_app import celery_app

KINDS = {"ingest": tasks.ingest, "retrain": tasks.retrain}


async def enqueue(
    session: AsyncSession, kind: str, user: User, ip: str | None, **kwargs: Any
) -> JobOut:
    task = KINDS[kind]
    result = await run_in_threadpool(task.delay, **kwargs)
    await audit.record(
        session,
        user_id=user.id,
        action=f"job.{kind}",
        target=f"job:{result.id}",
        details={"job_id": result.id, **kwargs},
        ip=ip,
    )
    return JobOut(id=result.id, kind=kind, state="PENDING")


def _status(job_id: str) -> dict[str, Any]:
    res = AsyncResult(job_id, app=celery_app)
    state = res.state
    info = res.info
    out: dict[str, Any] = {"id": job_id, "state": state, "kind": None}
    name = getattr(res, "name", None)
    if name:
        out["kind"] = str(name).removeprefix("foodguard.")
    if state == "PROGRESS" and isinstance(info, dict):
        out["progress"] = info
    elif state == "SUCCESS":
        out["result"] = info if isinstance(info, dict) else {"value": info}
    elif state == "FAILURE":
        out["error"] = str(info)
    return out


async def status(job_id: str) -> JobOut:
    return JobOut(**await run_in_threadpool(_status, job_id))


async def recent(session: AsyncSession, limit: int = 20) -> list[JobOut]:
    """Jobs triggered from the UI (from the audit log), with their current state."""
    rows = await session.scalars(
        select(AuditLog)
        .where(AuditLog.action.startswith("job."))
        .order_by(AuditLog.id.desc())
        .limit(limit)
    )
    out = []
    for row in rows:
        job_id = str(row.details.get("job_id", ""))
        if not job_id:
            continue
        job = await status(job_id)
        job.kind = row.action.removeprefix("job.")
        job.requested_at = row.created_at
        out.append(job)
    return out
