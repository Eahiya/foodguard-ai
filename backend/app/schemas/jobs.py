"""Pipeline job status."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class JobOut(BaseModel):
    """State is Celery's: PENDING (queued or unknown), STARTED, PROGRESS, SUCCESS,
    FAILURE, RETRY or REVOKED."""

    id: str
    kind: str | None = None
    state: str
    progress: dict[str, Any] | None = None
    result: dict[str, Any] | None = None
    error: str | None = None
    requested_at: datetime | None = None


class RetrainRequest(BaseModel):
    trials: int | None = Field(default=None, ge=0, le=200, description="Optuna trials")
