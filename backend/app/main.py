"""FastAPI application factory and entry point (`uvicorn app.main:app`)."""

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi.errors import RateLimitExceeded

from app.api.deps import csrf_protect
from app.api.v1 import actions, auth, data, feedback, health, jobs, system, triggers, users
from app.core.config import Settings, get_settings
from app.core.errors import register_error_handlers
from app.core.logging import RequestIdMiddleware, configure_logging
from app.core.ratelimit import limiter, rate_limit_handler

API_PREFIX = "/api/v1"


def check_settings(settings: Settings) -> None:
    """Refuse to start in production with an unsafe configuration."""
    if not settings.is_production:
        return
    if len(settings.jwt_secret) < 32 or settings.jwt_secret.startswith("change-me"):
        raise RuntimeError("JWT_SECRET must be a random string of at least 32 characters")
    if settings.frontend_origin == "*":
        raise RuntimeError("FRONTEND_ORIGIN must be the frontend's exact origin")


def create_app() -> FastAPI:
    """Build the FastAPI app with middleware, error handlers and routers."""
    settings = get_settings()
    check_settings(settings)
    configure_logging(settings.log_level)

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        openapi_url=f"{API_PREFIX}/openapi.json",
        docs_url=f"{API_PREFIX}/docs",
        redoc_url=None,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_origin],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "X-Request-ID", "X-CSRF-Token"],
    )
    app.add_middleware(RequestIdMiddleware, slow_ms=settings.slow_request_ms)
    register_error_handlers(app)
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, rate_limit_handler)

    app.include_router(health.router, prefix=API_PREFIX)
    protected = [Depends(csrf_protect)]
    for module in (auth, users, data, actions, triggers, feedback, jobs, system):
        app.include_router(module.router, prefix=API_PREFIX, dependencies=protected)
    # Root-level alias so container health checks don't depend on the API prefix.
    app.add_api_route("/health", health.health, include_in_schema=False)
    return app


app = create_app()
