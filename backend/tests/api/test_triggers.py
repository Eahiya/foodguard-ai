"""Anticipatory-action triggers: CRUD, roles, audit and status from the archive."""

from __future__ import annotations

from typing import Any

import httpx


def _body(**over: Any) -> dict[str, Any]:
    return {
        "name": "Maize in Kenya",
        "iso3": "ken",
        "commodity": "maize",
        "horizon": 3,
        "threshold": 0.05,
        "consecutive": 1,
        "action": "Pre-position cash for 5,000 households",
    } | over


async def test_trigger_lifecycle(analyst: httpx.AsyncClient, admin: httpx.AsyncClient) -> None:
    r = await analyst.post("/api/v1/triggers", json=_body())
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["is_demo"] is True
    (t,) = [i for i in body["items"] if i["name"] == "Maize in Kenya"]
    assert t["iso3"] == "KEN" and t["country"] == "Kenya"
    # Demo Mode archives one published forecast per series: a 5% threshold is crossed.
    assert t["latest"] is not None and t["latest"]["spike_prob"] >= 0.05
    assert t["status"] == "met" and t["streak"] == 1 and t["met_since"]
    assert len(t["history"]) == 1

    # A longer run cannot be met by one forecast yet: watch.
    r = await analyst.patch(f"/api/v1/triggers/{t['id']}", json={"consecutive": 3})
    (t2,) = [i for i in r.json()["items"] if i["id"] == t["id"]]
    assert t2["status"] == "watch" and t2["met_since"] is None

    r = await analyst.patch(f"/api/v1/triggers/{t['id']}", json={"is_active": False})
    (t3,) = [i for i in r.json()["items"] if i["id"] == t["id"]]
    assert t3["status"] == "inactive"

    listed = (await analyst.get("/api/v1/triggers", params={"iso3": "KEN"})).json()["items"]
    assert any(i["id"] == t["id"] for i in listed)

    assert (await analyst.delete(f"/api/v1/triggers/{t['id']}")).status_code == 204
    assert (await analyst.delete(f"/api/v1/triggers/{t['id']}")).status_code == 404

    log = (await admin.get("/api/v1/audit-log", params={"action": "trigger."})).json()
    actions = [e["action"] for e in log["items"] if e["target"] == f"trigger:{t['id']}"]
    assert sorted(actions) == [
        "trigger.create",
        "trigger.delete",
        "trigger.update",
        "trigger.update",
    ]


async def test_triggers_validate(analyst: httpx.AsyncClient) -> None:
    for bad, status in [
        (_body(threshold=1.2), 422),
        (_body(consecutive=7), 422),
        (_body(threshold=0.5, watch_threshold=0.6), 422),
        (_body(name=""), 422),
        (_body(iso3="XXX"), 404),
        (_body(commodity="bread"), 404),
    ]:
        r = await analyst.post("/api/v1/triggers", json=bad)
        assert r.status_code == status, (bad, r.text)
    r = await analyst.patch("/api/v1/triggers/999999", json={"threshold": 0.5})
    assert r.status_code == 404


async def test_viewers_read_but_cannot_change_triggers(
    viewer: httpx.AsyncClient, anon: httpx.AsyncClient
) -> None:
    assert (await viewer.get("/api/v1/triggers")).status_code == 200
    assert (await viewer.post("/api/v1/triggers", json=_body())).status_code == 403
    assert (await anon.get("/api/v1/triggers")).status_code == 401
