"""Brief endpoint: JSON and plain text, every language."""

from __future__ import annotations

import httpx


async def test_brief_json_and_text(viewer: httpx.AsyncClient) -> None:
    r = await viewer.get("/api/v1/brief/bgd")
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["iso3"] == "BGD" and b["lang"] == "en" and b["model_version"]
    assert b["text"].startswith("FoodGuard AI: Bangladesh")
    assert "Rice:" in b["text"] and "DEMO: synthetic data." in b["text"]
    assert b["chars"] == len(b["text"]) and b["sms_parts"] >= 1
    assert [x["code"] for x in b["languages"]] == ["en", "fr", "es", "bn"]

    t = await viewer.get("/api/v1/brief/BGD", params={"format": "text", "lang": "bn"})
    assert t.status_code == 200 and t.headers["content-type"].startswith("text/plain")
    assert "চাল" in t.text

    assert (await viewer.get("/api/v1/brief/BGD", params={"lang": "xx"})).status_code == 422


async def test_brief_needs_sign_in(anon: httpx.AsyncClient) -> None:
    assert (await anon.get("/api/v1/brief/BGD")).status_code == 401
