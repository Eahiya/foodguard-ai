"""Structured JSON logging with a per-request ID.

The request ID is stored in a context variable by `RequestIdMiddleware` and added to
every log record, so all lines produced while handling one request can be correlated.
"""

import json
import logging
import sys
import time
import uuid
from contextvars import ContextVar
from datetime import UTC, datetime

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response
from starlette.types import ASGIApp

from app.core.metrics import metrics

request_id_ctx: ContextVar[str] = ContextVar("request_id", default="-")

REQUEST_ID_HEADER = "X-Request-ID"


class JsonFormatter(logging.Formatter):
    """Format log records as one JSON object per line."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "ts": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
            "request_id": request_id_ctx.get(),
        }
        extra = getattr(record, "extra_fields", None)
        if isinstance(extra, dict):
            payload.update(extra)
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def configure_logging(level: str = "INFO") -> None:
    """Send all logs (including uvicorn's) to stdout as JSON."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        logging.getLogger(name).handlers = []
        logging.getLogger(name).propagate = True


access_logger = logging.getLogger("foodguard.access")


def route_template(request: Request) -> str:
    """The matched route's path template (``/api/v1/countries/{iso3}``), so statistics
    group by endpoint, not by every country code; ``unmatched`` for unknown paths."""
    if request.scope.get("route") is None:
        return "unmatched"
    # Rebuild from the real path: the route's own ``path`` leaves out router prefixes.
    parts = request.url.path.split("/")
    names = {str(v): k for k, v in request.scope.get("path_params", {}).items()}
    return "/".join(f"{{{names[p]}}}" if p in names else p for p in parts)


class RequestIdMiddleware(BaseHTTPMiddleware):
    """Attach a request ID to logs and the response, write one access-log line and
    record the request in ``app.core.metrics``.

    The ID comes from the client's `X-Request-ID` header or is a new UUID. Uvicorn's own
    access log is turned off (`--no-access-log`) because it runs after the ID is cleared.
    An unhandled error is logged here, while the request ID is still set; requests slower
    than ``slow_ms`` are logged as warnings.
    """

    def __init__(self, app: ASGIApp, slow_ms: float = 1000.0) -> None:
        super().__init__(app)
        self.slow_ms = slow_ms

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        rid = request.headers.get(REQUEST_ID_HEADER) or uuid.uuid4().hex
        token = request_id_ctx.set(rid)
        start = time.perf_counter()
        status = 500
        error: str | None = None
        try:
            response = await call_next(request)
            status = response.status_code
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"[:300]
            access_logger.exception("Unhandled error")
            raise
        finally:
            duration = round((time.perf_counter() - start) * 1000, 1)
            route = route_template(request)
            fields = {
                "method": request.method,
                "path": request.url.path,
                "route": route,
                "status": status,
                "duration_ms": duration,
            }
            if duration >= self.slow_ms:
                access_logger.warning("slow request", extra={"extra_fields": fields})
            else:
                access_logger.info("request", extra={"extra_fields": fields})
            metrics.record(request.method, route, status, duration, rid, error)
            request_id_ctx.reset(token)
        response.headers[REQUEST_ID_HEADER] = rid
        return response
