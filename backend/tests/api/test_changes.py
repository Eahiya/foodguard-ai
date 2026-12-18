"""GET /changes: viewers only, and honest when there is no earlier update."""

from __future__ import annotations

import httpx


async def test_changes_needs_sign_in(anon: httpx.AsyncClient) -> None:
    assert (await anon.get("/api/v1/changes")).status_code == 401


async def test_changes_shape(viewer: httpx.AsyncClient) -> None:
    from app.core import cache

    await cache.invalidate()
    r = await viewer.get("/api/v1/changes")
    assert r.status_code == 200
    body = r.json()
    assert body["model_version"]
    assert body["series"] == body["unchanged"] + body["new_series"] + len(body["forecast_changes"])
    if body["previous_model"] is None:
        assert body["forecast_changes"] == [] and body["new_series"] == body["series"]
    moves = [abs(m["change_pct"]) for m in body["price_moves"]]
    assert moves == sorted(moves, reverse=True)
