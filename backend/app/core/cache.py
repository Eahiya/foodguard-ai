"""Response cache for heavy GET endpoints.

Keys include a *generation* number stored in Redis (``fg:cache:gen``). Publishing new
forecasts or promoting a model bumps the generation, so every old entry is ignored at
once (and expires on its TTL) without scanning keys. If Redis is unreachable the cache
steps aside and the value is computed directly. ``CACHE_BACKEND=memory`` keeps entries in
process (tests); ``none`` disables caching.
"""

from __future__ import annotations

import hashlib
import json
import logging
import time
from collections.abc import Awaitable, Callable
from typing import Any

import redis
import redis.asyncio as aioredis

from app.core.config import get_settings

logger = logging.getLogger(__name__)

GEN_KEY = "fg:cache:gen"
PREFIX = "fg:cache"

_memory: dict[str, tuple[float, str]] = {}
_memory_gen = 0
_client: aioredis.Redis | None = None


def reset() -> None:
    """Forget in-process state (tests)."""
    global _memory_gen, _client
    _memory.clear()
    _memory_gen = 0
    _client = None


def _backend() -> str:
    return get_settings().cache_backend


def _redis() -> aioredis.Redis:
    global _client
    if _client is None:
        _client = aioredis.from_url(  # type: ignore[no-untyped-call, unused-ignore]
            get_settings().redis_url, socket_timeout=0.5, socket_connect_timeout=0.5
        )
    return _client


def make_key(namespace: str, params: dict[str, Any]) -> str:
    digest = hashlib.sha1(
        json.dumps(params, sort_keys=True, default=str).encode(), usedforsecurity=False
    ).hexdigest()[:16]
    return f"{namespace}:{digest}"


async def get_or_set(
    namespace: str, params: dict[str, Any], producer: Callable[[], Awaitable[Any]]
) -> Any:
    """Cached JSON-serialisable value for (namespace, params), computed on a miss."""
    backend = _backend()
    ttl = get_settings().cache_ttl_seconds
    key = make_key(namespace, params)
    if backend == "memory":
        full = f"{_memory_gen}:{key}"
        hit = _memory.get(full)
        if hit and hit[0] > time.monotonic():
            return json.loads(hit[1])
        value = await producer()
        _memory[full] = (time.monotonic() + ttl, json.dumps(value, default=str))
        return value
    if backend != "redis":
        return await producer()

    client = _redis()
    try:
        gen = int(await client.get(GEN_KEY) or 0)
        full = f"{PREFIX}:{gen}:{key}"
        raw = await client.get(full)
        if raw is not None:
            return json.loads(raw)
    except (redis.RedisError, OSError) as exc:
        logger.warning("Cache unavailable, computing directly: %s", exc)
        return await producer()
    value = await producer()
    try:
        await client.set(full, json.dumps(value, default=str), ex=ttl)
    except (redis.RedisError, OSError) as exc:
        logger.warning("Cache write failed: %s", exc)
    return value


async def invalidate() -> None:
    """Drop every cached response (bump the generation)."""
    global _memory_gen
    backend = _backend()
    if backend == "memory":
        _memory_gen += 1
        _memory.clear()
        return
    if backend != "redis":
        return
    try:
        await _redis().incr(GEN_KEY)
    except (redis.RedisError, OSError) as exc:
        logger.warning("Cache invalidation failed: %s", exc)


def invalidate_sync() -> None:
    """Same as :func:`invalidate`, for Celery tasks (blocking client)."""
    global _memory_gen
    backend = _backend()
    if backend == "memory":
        _memory_gen += 1
        _memory.clear()
        return
    if backend != "redis":
        return
    try:
        client = redis.Redis.from_url(get_settings().redis_url, socket_timeout=1)
        client.incr(GEN_KEY)
        client.close()
    except (redis.RedisError, OSError) as exc:
        logger.warning("Cache invalidation failed: %s", exc)
