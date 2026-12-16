"""Crisis replay endpoints, fed by the ML package's ``store_replays``."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from foodguard_ml.db import get_engine
from foodguard_ml.evaluation.run import evaluation_dir, store_replays


def _path(onset: str, probs: list[float | None]) -> list[dict[str, Any]]:
    import pandas as pd

    start = pd.Period(onset, "M") - 3
    return [
        {
            "month": str(start + i),
            "offset": i - 3,
            "prob": p,
            "band": 2 if i >= 3 else 0,
            "price": 30.0 + i,
        }
        for i, p in enumerate(probs)
    ]


EPISODES = [
    {
        "iso3": "BGD",
        "commodity": "rice",
        "onset": "2018-05",
        "end": "2018-06",
        "duration_months": 2,
        "peak_band": "Crisis",
        "warned": True,
        "lead_months": 2,
        "max_prob_before": 0.71,
        "path": _path("2018-05", [0.2, 0.71, 0.6, 0.8, 0.7]),
        "shocks": [],
    },
    {
        "iso3": "KEN",
        "commodity": "maize",
        "onset": "2017-03",
        "end": "2017-03",
        "duration_months": 1,
        "peak_band": "Alert",
        "warned": False,
        "lead_months": 0,
        "max_prob_before": 0.3,
        "path": _path("2017-03", [0.1, 0.2, 0.3, None, 0.4]),
        "shocks": [{"key": "test-shock", "title": "A test shock", "start": "2017-02"}],
    },
]


@pytest.fixture
def stored_replays(api_database: dict[str, Any]) -> list[dict[str, Any]]:
    out = evaluation_dir(demo=True)
    out.mkdir(parents=True, exist_ok=True)
    (out / "replays.json").write_text(json.dumps({"data_hash": "abc", "episodes": EPISODES}))
    engine = get_engine()
    assert engine is not None
    try:
        assert store_replays(engine, demo=True) == 2
        # A second store replaces, never duplicates.
        assert store_replays(engine, demo=True) == 2
    finally:
        engine.dispose()
    return EPISODES


async def test_replay_list_counts_and_filters(
    viewer: httpx.AsyncClient, stored_replays: list[dict[str, Any]]
) -> None:
    r = await viewer.get("/api/v1/replays")
    assert r.status_code == 200
    body = r.json()
    assert body["is_demo"] is True and body["data_hash"] == "abc"
    assert body["episodes"] == 2 and body["warned"] == 1 and body["warned_share"] == 0.5
    assert body["lead_counts"] == {"0": 1, "1": 0, "2": 1, "3": 0}
    assert [i["onset_month"] for i in body["items"]] == ["2018-05-01", "2017-03-01"]
    assert body["items"][0]["country"] == "Bangladesh"
    assert body["shocks"] == [
        {
            "key": "test-shock",
            "title": "A test shock",
            "start": "2017-02",
            "episodes": 1,
            "warned": 0,
        }
    ]
    ken = (await viewer.get("/api/v1/replays", params={"iso3": "ken"})).json()
    assert [i["iso3"] for i in ken["items"]] == ["KEN"] and ken["warned_share"] == 0.0
    recent = (await viewer.get("/api/v1/replays", params={"since": "2018-01"})).json()
    assert recent["episodes"] == 1
    none = (await viewer.get("/api/v1/replays", params={"commodity": "wheat"})).json()
    assert none["episodes"] == 0 and none["warned_share"] is None and none["items"] == []


async def test_replay_detail_has_path_with_band_names(
    viewer: httpx.AsyncClient, stored_replays: list[dict[str, Any]]
) -> None:
    items = (await viewer.get("/api/v1/replays")).json()["items"]
    ken = next(i for i in items if i["iso3"] == "KEN")
    r = await viewer.get(f"/api/v1/replays/{ken['id']}")
    assert r.status_code == 200
    body = r.json()
    assert body["peak_band"] == "Alert" and body["unit"] and body["currency"]
    assert [p["offset"] for p in body["path"]] == [-3, -2, -1, 0, 1]
    assert body["path"][3]["prob"] is None and body["path"][3]["band"] == "Alert"
    assert body["path"][0]["band"] == "Normal"


@pytest.mark.parametrize(
    ("url", "status"),
    [
        ("/api/v1/replays/999999", 404),
        ("/api/v1/replays/0", 422),
        ("/api/v1/replays?iso3=KENYA", 422),
        ("/api/v1/replays?since=last-year", 422),
    ],
)
async def test_replay_errors(
    viewer: httpx.AsyncClient, stored_replays: list[dict[str, Any]], url: str, status: int
) -> None:
    r = await viewer.get(url)
    assert r.status_code == status and "error" in r.json()


async def test_replays_need_sign_in(anon: httpx.AsyncClient) -> None:
    assert (await anon.get("/api/v1/replays")).status_code == 401
