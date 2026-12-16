"""Public liveness and build-info endpoints."""

import asyncio
from typing import Literal

import redis.asyncio as aioredis
from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import get_settings

router = APIRouter(tags=["health"])

ComponentStatus = Literal["ok", "unavailable"]


class HealthResponse(BaseModel):
    """Liveness plus a best-effort check of the database and Redis."""

    status: Literal["ok"]
    database: ComponentStatus
    redis: ComponentStatus
    demo_mode: bool


class VersionResponse(BaseModel):
    """Build information."""

    name: str
    version: str
    git_sha: str
    environment: str


async def _check_database(url: str) -> ComponentStatus:
    engine = create_async_engine(url, pool_pre_ping=False)
    try:
        async with asyncio.timeout(2):
            async with engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
        return "ok"
    except Exception:
        return "unavailable"
    finally:
        await engine.dispose()


async def _check_redis(url: str) -> ComponentStatus:
    # redis-py < 7 ships from_url untyped; newer versions type it (hence unused-ignore).
    client = aioredis.from_url(  # type: ignore[no-untyped-call, unused-ignore]
        url, socket_connect_timeout=2, socket_timeout=2
    )
    try:
        await client.ping()
        return "ok"
    except Exception:
        return "unavailable"
    finally:
        await client.aclose()


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    """The API process is alive; also reports whether its dependencies answer."""
    settings = get_settings()
    db_status, redis_status = await asyncio.gather(
        _check_database(settings.database_url), _check_redis(settings.redis_url)
    )
    return HealthResponse(
        status="ok",
        database=db_status,
        redis=redis_status,
        demo_mode=settings.demo_mode,
    )


@router.get("/version", response_model=VersionResponse)
async def version() -> VersionResponse:
    """Name, version, commit and environment of the running build."""
    s = get_settings()
    return VersionResponse(
        name=s.app_name,
        version=s.app_version,
        git_sha=s.git_sha,
        environment=s.environment,
    )
