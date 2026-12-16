"""Admin: trigger pipeline jobs and follow their progress."""

from typing import Annotated

from fastapi import APIRouter, Path, Request

from app.api.deps import Admin, SessionDep, client_ip
from app.schemas.jobs import JobOut, RetrainRequest
from app.services import jobs

router = APIRouter(prefix="/jobs", tags=["jobs"])

JobId = Annotated[str, Path(pattern=r"^[A-Za-z0-9-]{8,64}$")]


@router.post("/ingest", response_model=JobOut, status_code=202)
async def ingest(admin: Admin, session: SessionDep, request: Request) -> JobOut:
    """Queue ingest → build → publish (as Beat does monthly)."""
    return await jobs.enqueue(session, "ingest", admin, client_ip(request))


@router.post("/retrain", response_model=JobOut, status_code=202)
async def retrain(
    admin: Admin, session: SessionDep, request: Request, body: RetrainRequest | None = None
) -> JobOut:
    """Queue evaluate → train → publish (as Beat does quarterly). The new version is
    not activated: promote it after checking its metrics."""
    trials = body.trials if body else None
    return await jobs.enqueue(session, "retrain", admin, client_ip(request), trials=trials)


@router.get("", response_model=list[JobOut])
async def recent(admin: Admin, session: SessionDep) -> list[JobOut]:
    """Recently triggered jobs and their state."""
    return await jobs.recent(session)


@router.get("/{job_id}", response_model=JobOut)
async def job(job_id: JobId, admin: Admin) -> JobOut:
    """State and progress of one job."""
    return await jobs.status(job_id)
