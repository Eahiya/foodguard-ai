"""Household food-basket cost."""

from __future__ import annotations

from typing import Any

import httpx
import pytest


async def test_basket_prices_lines_and_adds_the_forecast(
    viewer: httpx.AsyncClient, api_database: dict[str, Any]
) -> None:
    r = await viewer.get("/api/v1/basket/bgd", params={"items": "rice:30,vegetable_oil:2.5"})
    assert r.status_code == 200
    body = r.json()
    assert body["iso3"] == "BGD" and body["country"] == "Bangladesh"
    assert body["model_version"] == api_database["version"] and body["is_demo"] is True
    assert body["complete"] is True and body["currency"]
    rice, oil = body["lines"]
    assert rice["commodity"] == "rice" and rice["quantity"] == 30
    assert rice["cost_now"] == pytest.approx(rice["price"] * 30)
    assert set(rice["forecast"]) == {"1", "3"}
    assert body["cost_now"] == pytest.approx(rice["cost_now"] + oil["cost_now"])
    for h in ("1", "3"):
        t = body["forecast"][h]
        assert t["p10"] <= t["p50"] <= t["p90"]
        assert t["p50"] == pytest.approx(rice["forecast"][h]["p50"] + oil["forecast"][h]["p50"])
        assert t["change"] == pytest.approx(t["p50"] / body["cost_now"] - 1)


async def test_basket_reports_lines_it_cannot_price(viewer: httpx.AsyncClient) -> None:
    # Nepal is a known country without Demo Mode prices.
    body = (await viewer.get("/api/v1/basket/NPL", params={"items": "rice:10"})).json()
    (rice,) = body["lines"]
    assert rice["missing"] and rice["cost_now"] is None and rice["forecast"] == {}
    assert body["complete"] is False and body["cost_now"] is None and body["forecast"] == {}


@pytest.mark.parametrize(
    ("params", "status"),
    [
        ({"items": "rice:0"}, 422),
        ({"items": "rice:5,rice:6"}, 422),
        ({"items": "rice"}, 422),
        ({"items": "rice:-3"}, 422),
        ({"items": "bread:5"}, 404),
        ({}, 422),
    ],
)
async def test_basket_validates(
    viewer: httpx.AsyncClient, params: dict[str, str], status: int
) -> None:
    r = await viewer.get("/api/v1/basket/BGD", params=params)
    assert r.status_code == status and "error" in r.json()


async def test_basket_needs_sign_in(anon: httpx.AsyncClient) -> None:
    assert (await anon.get("/api/v1/basket/BGD?items=rice:1")).status_code == 401
