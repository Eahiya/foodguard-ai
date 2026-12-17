"""Market-level detail."""

from __future__ import annotations

from typing import Any

import httpx
import pytest


async def test_markets_compare_each_market_with_the_national_median(
    viewer: httpx.AsyncClient, api_database: dict[str, Any]
) -> None:
    r = await viewer.get("/api/v1/markets/bgd", params={"commodity": "rice"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["iso3"] == "BGD" and body["is_demo"] is True
    assert body["model_version"] == api_database["version"] and body["data_as_of"]
    assert len(body["markets"]) == 5
    assert all(m["name"].startswith("Demo market") for m in body["markets"])
    # Demo markets are built around the national median, so the spread's median is it.
    for p in body["path"]:
        if p["markets"]:
            assert p["median"] == pytest.approx(p["national"])
            assert p["low"] <= p["p25"] <= p["median"] <= p["p75"] <= p["high"]
    latest = body["latest_month"]
    assert set(body["forecast_change"]) == {"1", "3"}
    for m in body["markets"]:
        assert m["latest_month"] == latest and m["months_behind"] == 0
        assert m["price"] == pytest.approx(body["national_price"] * (1 + m["vs_national"]))
        for h, change in body["forecast_change"].items():
            assert m["projected"][h] == pytest.approx(m["price"] * (1 + change))
    # Cheapest first.
    devs = [m["vs_national"] for m in body["markets"]]
    assert devs == sorted(devs)


async def test_markets_for_a_country_without_prices(viewer: httpx.AsyncClient) -> None:
    body = (await viewer.get("/api/v1/markets/NPL", params={"commodity": "rice"})).json()
    assert body["markets"] == [] and body["path"] == [] and body["latest_month"] is None


@pytest.mark.parametrize(
    ("url", "status"),
    [
        ("/api/v1/markets/BGD?commodity=bread", 404),
        ("/api/v1/markets/XXX?commodity=rice", 404),
        ("/api/v1/markets/BGD", 422),
    ],
)
async def test_markets_validate(viewer: httpx.AsyncClient, url: str, status: int) -> None:
    assert (await viewer.get(url)).status_code == status


async def test_markets_need_sign_in(anon: httpx.AsyncClient) -> None:
    assert (await anon.get("/api/v1/markets/BGD?commodity=rice")).status_code == 401
