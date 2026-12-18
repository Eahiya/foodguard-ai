"""Forecasts from series whose data stopped long ago are flagged, not shown as current."""

from __future__ import annotations

from datetime import date
from typing import Any

import httpx
import pytest

from app.services import alerts, exposure, forecasts


async def _future(*_: Any) -> date:
    return date(2100, 1, 1)  # every origin is older than this, so every series is stale


async def test_current_forecasts_are_not_flagged(viewer: httpx.AsyncClient) -> None:
    from app.core import cache

    await cache.invalidate()
    ov = (await viewer.get("/api/v1/overview", params={"commodity": "maize"})).json()
    assert ov["items"] and not any(i["stale"] for i in ov["items"])
    ex = (await viewer.get("/api/v1/exposure", params={"threshold": 0.05})).json()
    assert ex["series_out_of_date"] == 0


async def test_out_of_date_series_are_flagged_and_left_out(
    viewer: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.core import cache

    await cache.invalidate()
    for module in (forecasts, exposure, alerts):
        monkeypatch.setattr(module, "current_from", _future)
    ov = (await viewer.get("/api/v1/overview", params={"commodity": "maize"})).json()
    assert ov["items"] and all(i["stale"] for i in ov["items"])
    # A chosen past month is shown as it was, not flagged.
    month = ov["available_months"][-1]
    past = await viewer.get("/api/v1/overview", params={"commodity": "maize", "month": month})
    assert not any(i["stale"] for i in past.json()["items"])
    iso3 = ov["items"][0]["iso3"]
    fc = await viewer.get(f"/api/v1/forecasts/{iso3}/maize")
    assert fc.status_code == 200 and all(f["stale"] for f in fc.json()["forecasts"])
    ex = (await viewer.get("/api/v1/exposure", params={"threshold": 0.05})).json()
    assert ex["items"] == [] and ex["people_exposed"] == 0 and ex["series_out_of_date"] > 0
