"""Feedback on forecasts: anyone signed in gives it, analysts read and resolve it."""

from __future__ import annotations

from typing import Any

import httpx


async def _forecast(client: httpx.AsyncClient) -> dict[str, Any]:
    r = await client.get("/api/v1/forecasts/BGD/rice")
    first: dict[str, Any] = r.json()["forecasts"][0]
    return first


async def test_feedback_lifecycle(
    viewer: httpx.AsyncClient, analyst: httpx.AsyncClient, admin: httpx.AsyncClient
) -> None:
    fc = await _forecast(viewer)
    r = await viewer.post(
        "/api/v1/feedback",
        json={"forecast_id": fc["id"], "verdict": "too_high", "comment": "  Harvest came early. "},
    )
    assert r.status_code == 201, r.text
    fb = r.json()
    assert fb["iso3"] == "BGD" and fb["country"] == "Bangladesh" and fb["commodity"] == "rice"
    assert fb["horizon"] == fc["horizon"] and fb["model_version"] == fc["model_version"]
    assert fb["p50"] == fc["p50"] and fb["comment"] == "Harvest came early."
    assert fb["mine"] is True and fb["resolved"] is False

    # Viewers give feedback but cannot read everyone's.
    assert (await viewer.get("/api/v1/feedback")).status_code == 403

    r = await analyst.get("/api/v1/feedback", params={"iso3": "bgd"})
    assert r.status_code == 200
    body = r.json()
    (item,) = [i for i in body["items"] if i["id"] == fb["id"]]
    assert item["mine"] is False
    counts = {s["verdict"]: s["count"] for s in body["summary"]}
    assert set(counts) == {"useful", "too_high", "too_low", "missing_context", "data_problem"}
    assert counts["too_high"] >= 1 and body["open"] >= 1

    r = await analyst.patch(f"/api/v1/feedback/{fb['id']}", json={"resolved": True})
    assert r.status_code == 200 and r.json()["resolved"] is True
    r = await analyst.get("/api/v1/feedback", params={"include_resolved": "false"})
    assert fb["id"] not in {i["id"] for i in r.json()["items"]}

    log = (await admin.get("/api/v1/audit-log", params={"action": "feedback."})).json()
    assert any(e["target"] == f"feedback:{fb['id']}" for e in log["items"])


async def test_feedback_validation(viewer: httpx.AsyncClient, anon: httpx.AsyncClient) -> None:
    fc = await _forecast(viewer)
    bad = await viewer.post("/api/v1/feedback", json={"forecast_id": fc["id"], "verdict": "meh"})
    assert bad.status_code == 422
    long = await viewer.post(
        "/api/v1/feedback",
        json={"forecast_id": fc["id"], "verdict": "useful", "comment": "x" * 1001},
    )
    assert long.status_code == 422
    missing = await viewer.post(
        "/api/v1/feedback", json={"forecast_id": 99999999, "verdict": "useful"}
    )
    assert missing.status_code == 404
    assert (
        await anon.post("/api/v1/feedback", json={"forecast_id": fc["id"], "verdict": "useful"})
    ).status_code in (
        401,
        403,
    )  # CSRF or sign-in check refuses it
