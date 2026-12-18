"""Admin: how the running system is doing (requests, errors, model and data freshness)."""

from typing import Any

from fastapi import APIRouter
from sqlalchemy import func, select

from app.api.deps import Admin, SessionDep
from app.core.config import get_settings
from app.core.metrics import metrics
from app.db.models import IngestionRun, ModelVersion, PanelMonthly
from app.schemas.system import SystemStatusOut

router = APIRouter(prefix="/system", tags=["system"])


@router.get("/status", response_model=SystemStatusOut)
async def status(admin: Admin, session: SessionDep) -> Any:
    """Build, database, active model, newest data month, last ingestion run, and this
    instance's request counts, error rate and response times per route (not cached)."""
    s = get_settings()
    database = "ok"
    model = latest = last = None
    try:
        model = (
            await session.execute(
                select(ModelVersion.version, ModelVersion.created_at).where(ModelVersion.is_active)
            )
        ).first()
        latest = await session.scalar(select(func.max(PanelMonthly.month)))
        last = (
            await session.execute(
                select(IngestionRun.source, IngestionRun.status, IngestionRun.finished_at)
                .where(IngestionRun.finished_at.is_not(None))
                .order_by(IngestionRun.finished_at.desc())
                .limit(1)
            )
        ).first()
    except Exception:
        database = "unavailable"
    return {
        "version": s.app_version,
        "git_sha": s.git_sha,
        "environment": s.environment,
        "demo_mode": s.demo_mode,
        "database": database,
        "model_version": model.version if model else None,
        "model_published_at": model.created_at if model else None,
        "latest_data_month": latest,
        "last_ingest": dict(last._mapping) if last else None,
        "requests": metrics.snapshot(),
    }
