"""Request statistics: counts, error classes, percentiles and recent server errors."""

from __future__ import annotations

from app.core.metrics import RECENT_ERRORS, Metrics


def test_counts_errors_and_percentiles_per_route() -> None:
    m = Metrics()
    for ms in range(1, 101):  # 1..100 ms
        m.record("GET", "/api/v1/countries/{iso3}", 200, float(ms), "r")
    m.record("GET", "/api/v1/countries/{iso3}", 404, 5.0, "r404")
    m.record("POST", "/api/v1/whatif", 500, 900.0, "r500", "ValueError: boom")
    snap = m.snapshot()
    assert snap["requests"] == 102
    assert snap["client_errors"] == 1 and snap["server_errors"] == 1
    assert snap["error_rate"] == round(1 / 102, 4)
    first, second = snap["routes"]
    assert first["route"] == "POST /api/v1/whatif"  # slowest first
    assert second["count"] == 101 and second["client_errors"] == 1
    assert 48 <= second["p50_ms"] <= 52 and 94 <= second["p95_ms"] <= 97
    assert second["max_ms"] == 100.0
    (err,) = snap["recent_errors"]
    assert err["request_id"] == "r500" and err["error"] == "ValueError: boom"


def test_recent_errors_are_capped_newest_first() -> None:
    m = Metrics()
    for i in range(RECENT_ERRORS + 5):
        m.record("GET", "/x", 503, 1.0, f"r{i}")
    errors = m.snapshot()["recent_errors"]
    assert len(errors) == RECENT_ERRORS
    assert errors[0]["request_id"] == f"r{RECENT_ERRORS + 4}"


def test_empty_snapshot() -> None:
    snap = Metrics().snapshot()
    assert snap["requests"] == 0 and snap["error_rate"] == 0.0 and snap["routes"] == []
