"""Read endpoints: happy paths against the populated demo database, and validation."""

from __future__ import annotations

from typing import Any

import httpx
import pytest


async def test_countries_and_commodities_have_coverage(viewer: httpx.AsyncClient) -> None:
    r = await viewer.get("/api/v1/countries", params={"with_data": True})
    assert r.status_code == 200
    countries = r.json()
    assert len(countries) == 6
    bgd = next(c for c in countries if c["iso3"] == "BGD")
    assert {c["commodity"] for c in bgd["coverage"]} and bgd["coverage"][0]["months"] > 60
    all_countries = (await viewer.get("/api/v1/countries")).json()
    assert len(all_countries) == 69
    commodities = (await viewer.get("/api/v1/commodities")).json()
    assert {c["code"] for c in commodities} == {"rice", "wheat", "maize", "vegetable_oil"}
    assert all(c["qualifying_countries"] == 6 for c in commodities)


async def test_overview_map_payload(
    viewer: httpx.AsyncClient, api_database: dict[str, Any]
) -> None:
    r = await viewer.get("/api/v1/overview", params={"commodity": "rice", "horizon": 3})
    assert r.status_code == 200
    body = r.json()
    assert body["model_version"] == api_database["version"] and body["is_demo"] is True
    assert len(body["items"]) == 6
    probs = [i["spike_prob"] for i in body["items"]]
    assert probs == sorted(probs, reverse=True)
    assert all(i["alps_band"] in {"normal", "stress", "alert", "crisis"} for i in body["items"])
    month = body["available_months"][0][:7]
    again = await viewer.get("/api/v1/overview", params={"commodity": "rice", "month": month})
    assert len(again.json()["items"]) == 6
    empty = await viewer.get("/api/v1/overview", params={"commodity": "rice", "month": "2001-01"})
    assert empty.json()["items"] == []


@pytest.mark.parametrize(
    "params",
    [{"commodity": "gold"}, {"horizon": 2}, {"horizon": 9}, {"month": "May 2026"}],
)
async def test_overview_validation(viewer: httpx.AsyncClient, params: dict[str, Any]) -> None:
    r = await viewer.get("/api/v1/overview", params=params)
    assert r.status_code in (404, 422)
    assert "error" in r.json()


async def test_series_has_prices_and_alps_bands(viewer: httpx.AsyncClient) -> None:
    r = await viewer.get("/api/v1/series/bgd/rice")
    assert r.status_code == 200
    body = r.json()
    assert body["iso3"] == "BGD" and body["is_demo"] is True and body["currency"]
    assert len(body["points"]) > 60
    assert any(p["alps_band"] for p in body["points"])
    later = (await viewer.get("/api/v1/series/BGD/rice", params={"start": "2018-01"})).json()
    assert all(p["month"] >= "2018-01" for p in later["points"])
    assert (await viewer.get("/api/v1/series/XXX/rice")).status_code == 404
    assert (await viewer.get("/api/v1/series/BG1/rice")).status_code == 422
    assert (await viewer.get("/api/v1/series/USA/rice")).status_code == 404


async def test_forecasts_and_explanations(
    viewer: httpx.AsyncClient, api_database: dict[str, Any]
) -> None:
    r = await viewer.get("/api/v1/forecasts/BGD/rice")
    assert r.status_code == 200
    body = r.json()
    assert [f["horizon"] for f in body["forecasts"]] == [1, 3]
    for f in body["forecasts"]:
        assert f["p10"] <= f["p50"] <= f["p90"] and 0 <= f["spike_prob"] <= 1
        assert f["model_version"] == api_database["version"]
    assert body["last_price"] > 0
    one = body["forecasts"][0]
    e = await viewer.get(f"/api/v1/explanations/{one['id']}")
    assert e.status_code == 200
    expl = e.json()
    assert len(expl["shap"]["price"]["top"]) == 10 and expl["narrative"]
    assert expl["forecast"]["id"] == one["id"]
    assert (await viewer.get("/api/v1/explanations/99999999")).status_code == 404
    assert (await viewer.get("/api/v1/explanations/0")).status_code == 422
    unknown = await viewer.get("/api/v1/forecasts/BGD/rice", params={"version": "nope"})
    assert unknown.status_code == 404


async def test_drivers(viewer: httpx.AsyncClient) -> None:
    r = await viewer.get("/api/v1/drivers/BGD", params={"months": 12})
    assert r.status_code == 200
    body = r.json()
    assert len(body["points"]) == 12 and "brent" in body["points"][-1]["values"]
    assert set(body["spike_drivers"]) == {"rice", "wheat", "maize", "vegetable_oil"}
    assert (await viewer.get("/api/v1/drivers/BGD", params={"months": 0})).status_code == 422


async def test_models_and_metrics(viewer: httpx.AsyncClient, api_database: dict[str, Any]) -> None:
    models = (await viewer.get("/api/v1/models")).json()
    assert models[0]["version"] == api_database["version"] and models[0]["is_active"]
    r = await viewer.get(f"/api/v1/models/{api_database['version']}/metrics")
    assert r.status_code == 200
    body = r.json()
    assert body["config"]["point_model"] == "lightgbm"
    assert "spike" in body["global_importance"]
    assert "method" in body["calibration"]
    assert (await viewer.get("/api/v1/models/nope/metrics")).status_code == 404


async def test_data_status(viewer: httpx.AsyncClient) -> None:
    r = await viewer.get("/api/v1/data/status")
    assert r.status_code == 200
    body = r.json()
    assert body["data_is_demo"] is True and body["latest_month"].startswith("2018-12")
    assert body["runs"][0]["source"] == "demo"
    assert body["freshness"][0]["last_success"]
    assert len(body["coverage"]) == 24 and all(c["qualifies"] for c in body["coverage"])


async def test_iks_calendar(viewer: httpx.AsyncClient) -> None:
    r = await viewer.get("/api/v1/iks/IND")
    assert r.status_code == 200
    body = r.json()
    assert {n["season"] for n in body["notes"]} == {"Kharif", "Rabi"}
    by_month = {m["month"]: m for m in body["calendar"]}
    assert by_month[6]["sowing"] == ["Kharif"] and by_month[12]["sowing"] == ["Rabi"]
    assert by_month[3]["harvest"] == ["Rabi"]
    assert "context only" in body["disclaimer"]
    eth = (await viewer.get("/api/v1/iks/ETH")).json()
    assert eth["notes"] == [] and any(m["lean_season"] for m in eth["calendar"])


async def test_responses_are_cached_and_invalidated(viewer: httpx.AsyncClient) -> None:
    from app.core import cache

    first = (await viewer.get("/api/v1/commodities")).json()
    assert any(k.startswith("0:commodities") for k in cache._memory)
    assert (await viewer.get("/api/v1/commodities")).json() == first
    await cache.invalidate()
    assert not cache._memory
    assert (await viewer.get("/api/v1/commodities")).json() == first


async def test_public_summary_needs_no_sign_in(
    anon: httpx.AsyncClient, api_database: dict[str, Any]
) -> None:
    r = await anon.get("/api/v1/summary")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["countries"] >= 6 and body["commodities"] == 4
    assert body["data_is_demo"] is True and body["latest_month"].startswith("2018-12")
    assert body["model_version"] == api_database["version"]
    assert set(body) >= {"mase_h1", "mase_h1_seasonal_naive", "spike_roc_auc"}
