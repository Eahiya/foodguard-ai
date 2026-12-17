"""People exposed to a forecast price spike."""

from __future__ import annotations

from typing import Any

import httpx

from foodguard_ml.reference import population


async def test_exposure_adds_up_people_where_a_spike_is_forecast(
    viewer: httpx.AsyncClient, api_database: dict[str, Any]
) -> None:
    low = (await viewer.get("/api/v1/exposure", params={"threshold": 0.05})).json()
    high = (await viewer.get("/api/v1/exposure", params={"threshold": 0.95})).json()
    assert low["model_version"] == api_database["version"] and low["is_demo"] is True
    assert low["horizon"] == 3 and low["countries_covered"] == len(low["items"]) > 0
    assert low["countries_exposed"] >= high["countries_exposed"]
    assert low["people_exposed"] >= high["people_exposed"]
    pop = population().set_index("iso3")
    exposed = [i for i in low["items"] if i["exposed"]]
    assert low["people_exposed"] == sum(i["population"] for i in exposed)
    assert low["poor_people_exposed"] == sum(i["people_in_poverty"] or 0 for i in exposed)
    for i in low["items"]:
        assert i["population"] == int(pop.loc[i["iso3"], "population"])
        assert all(c["spike_prob"] >= 0.05 for c in i["commodities"])
        assert i["exposed"] == bool(i["commodities"])
    # Exposed countries come first.
    flags = [i["exposed"] for i in low["items"]]
    assert flags == sorted(flags, reverse=True)
    assert "World Bank" in low["population_source"] and "$" in low["poverty_line"]


async def test_exposure_validates(viewer: httpx.AsyncClient, anon: httpx.AsyncClient) -> None:
    assert (await viewer.get("/api/v1/exposure?horizon=2")).status_code == 422
    assert (await viewer.get("/api/v1/exposure?threshold=1.5")).status_code == 422
    assert (await viewer.get("/api/v1/exposure?horizon=1")).json()["horizon"] == 1
    assert (await anon.get("/api/v1/exposure")).status_code == 401
