"""System status: admins only; requests are grouped by route template."""

from __future__ import annotations

from typing import Any

import httpx

from app.core.metrics import metrics


async def test_status_is_admin_only(viewer: httpx.AsyncClient, anon: httpx.AsyncClient) -> None:
    assert (await anon.get("/api/v1/system/status")).status_code == 401
    assert (await viewer.get("/api/v1/system/status")).status_code == 403


async def test_status_reports_model_data_and_requests(admin: httpx.AsyncClient) -> None:
    metrics.reset()
    await admin.get("/api/v1/health", headers={"X-Request-ID": "trace-me"})
    await admin.get("/api/v1/does-not-exist")
    r = await admin.get("/api/v1/system/status")
    assert r.status_code == 200
    body = r.json()
    assert body["database"] == "ok"
    assert body["model_version"]
    assert body["latest_data_month"]
    req = body["requests"]
    routes = {x["route"]: x for x in req["routes"]}
    assert routes["GET /api/v1/health"]["count"] == 1
    # Unknown paths are grouped, so random URLs cannot grow the table.
    assert routes["GET unmatched"]["client_errors"] == 1
    assert req["requests"] >= 2


async def test_route_template_hides_path_values(admin: httpx.AsyncClient) -> None:
    metrics.reset()
    await admin.get("/api/v1/iks/BGD")
    await admin.get("/api/v1/iks/IND")
    routes = {x["route"]: x for x in metrics.snapshot()["routes"]}
    assert routes["GET /api/v1/iks/{iso3}"]["count"] == 2


async def test_unhandled_error_is_recorded_with_its_request_id(app: Any) -> None:
    def boom() -> None:
        raise RuntimeError("kaput")

    app.add_api_route("/api/v1/test-boom", boom)
    metrics.reset()
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.get("/api/v1/test-boom", headers={"X-Request-ID": "boom-1"})
    assert r.status_code == 500
    assert r.json()["error"]["code"] == "internal_error"
    (err,) = metrics.snapshot()["recent_errors"]
    assert err["request_id"] == "boom-1"
    assert err["route"] == "GET /api/v1/test-boom"
    assert err["error"] == "RuntimeError: kaput"
