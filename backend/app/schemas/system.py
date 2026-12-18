"""System status (Admin page)."""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel


class RouteStatsOut(BaseModel):
    route: str
    count: int
    client_errors: int
    server_errors: int
    p50_ms: float
    p95_ms: float
    max_ms: float


class RecentErrorOut(BaseModel):
    at: datetime
    route: str
    status: int
    request_id: str
    error: str | None = None


class RequestsOut(BaseModel):
    """This API instance's requests since it started (see ``app.core.metrics``)."""

    instance_id: str
    started_at: datetime
    requests: int
    client_errors: int
    server_errors: int
    error_rate: float
    routes: list[RouteStatsOut]
    recent_errors: list[RecentErrorOut]


class LastIngestOut(BaseModel):
    source: str
    status: str
    finished_at: datetime | None


class SystemStatusOut(BaseModel):
    version: str
    git_sha: str
    environment: str
    demo_mode: bool
    database: str
    model_version: str | None
    model_published_at: datetime | None
    latest_data_month: date | None
    last_ingest: LastIngestOut | None
    requests: RequestsOut
