"""Request statistics kept in memory by this API process.

``RequestIdMiddleware`` records every request here: per route, the count, the 4xx and 5xx
responses and recent response times (for the median and 95th percentile), and the last
few server errors with their request IDs. ``GET /api/v1/system/status`` reports them.

The numbers cover this process since it started: no database writes, nothing to set up.
A platform that runs several instances (Vercel) has one set per instance, and they reset
when an instance is replaced; for history across instances, read the JSON logs.
"""

from __future__ import annotations

import statistics
import threading
import uuid
from collections import deque
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

# Response times kept per route for the percentiles (the most recent ones).
WINDOW = 500
# Server errors kept for the status page.
RECENT_ERRORS = 20


@dataclass
class RouteStats:
    count: int = 0
    client_errors: int = 0
    server_errors: int = 0
    durations_ms: deque[float] = field(default_factory=lambda: deque(maxlen=WINDOW))
    max_ms: float = 0.0


def _percentile(values: list[float], q: float) -> float:
    if len(values) == 1:
        return values[0]
    return statistics.quantiles(values, n=100, method="inclusive")[int(q) - 1]


class Metrics:
    """Thread-safe counters; one instance per process (``metrics`` below)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.instance_id = uuid.uuid4().hex[:8]
        self.started_at = datetime.now(UTC)
        self._routes: dict[str, RouteStats] = {}
        self._errors: deque[dict[str, Any]] = deque(maxlen=RECENT_ERRORS)

    def record(
        self,
        method: str,
        route: str,
        status: int,
        duration_ms: float,
        request_id: str,
        error: str | None = None,
    ) -> None:
        key = f"{method} {route}"
        with self._lock:
            stats = self._routes.setdefault(key, RouteStats())
            stats.count += 1
            stats.durations_ms.append(duration_ms)
            stats.max_ms = max(stats.max_ms, duration_ms)
            if 400 <= status < 500:
                stats.client_errors += 1
            elif status >= 500:
                stats.server_errors += 1
                self._errors.appendleft(
                    {
                        "at": datetime.now(UTC),
                        "route": key,
                        "status": status,
                        "request_id": request_id,
                        "error": error,
                    }
                )

    def snapshot(self) -> dict[str, Any]:
        """Totals, per-route figures (slowest first) and recent server errors."""
        with self._lock:
            routes: list[dict[str, Any]] = []
            for key, s in self._routes.items():
                times = list(s.durations_ms)
                routes.append(
                    {
                        "route": key,
                        "count": s.count,
                        "client_errors": s.client_errors,
                        "server_errors": s.server_errors,
                        "p50_ms": round(_percentile(times, 50), 1),
                        "p95_ms": round(_percentile(times, 95), 1),
                        "max_ms": round(s.max_ms, 1),
                    }
                )
            errors = list(self._errors)
        total = sum(r["count"] for r in routes)
        server = sum(r["server_errors"] for r in routes)
        client = sum(r["client_errors"] for r in routes)
        routes.sort(key=lambda r: r["p95_ms"], reverse=True)
        return {
            "instance_id": self.instance_id,
            "started_at": self.started_at,
            "requests": total,
            "client_errors": client,
            "server_errors": server,
            "error_rate": round(server / total, 4) if total else 0.0,
            "routes": routes,
            "recent_errors": errors,
        }

    def reset(self) -> None:
        """Clear everything (tests)."""
        with self._lock:
            self._routes.clear()
            self._errors.clear()


metrics = Metrics()
