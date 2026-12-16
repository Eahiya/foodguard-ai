"""Rate limiting with slowapi. Counters live in Redis (``RATE_LIMIT_STORAGE`` or
``REDIS_URL``) and fall back to process memory if Redis is unreachable."""

from fastapi import Request
from fastapi.responses import JSONResponse
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from app.core.config import get_settings
from app.core.errors import error_body


def _storage() -> str:
    s = get_settings()
    return s.rate_limit_storage or s.redis_url


limiter = Limiter(
    key_func=get_remote_address,
    storage_uri=_storage(),
    in_memory_fallback_enabled=True,
    headers_enabled=False,
)


def auth_limit() -> str:
    return get_settings().rate_limit_auth


def whatif_limit() -> str:
    return get_settings().rate_limit_whatif


async def rate_limit_handler(_: Request, exc: Exception) -> JSONResponse:
    """Rate-limit errors in the standard error format."""
    detail = str(exc.detail) if isinstance(exc, RateLimitExceeded) else "rate limit exceeded"
    return JSONResponse(
        error_body("rate_limited", "Too many requests, try again later", {"limit": detail}),
        429,
        headers={"Retry-After": "60"},
    )
