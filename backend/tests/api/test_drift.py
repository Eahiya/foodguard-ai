"""Data drift endpoint."""

from __future__ import annotations

import httpx


async def test_drift_reports_monitored_features(viewer: httpx.AsyncClient) -> None:
    r = await viewer.get("/api/v1/models/drift")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["is_demo"] is True
    assert body["status"] in {"stable", "moderate", "major"}
    assert body["recent"]["rows"] > 0 and body["reference"]["rows"] > body["recent"]["rows"]
    assert body["recent"]["start"] > body["reference"]["end"]
    names = {f["feature"] for f in body["features"]}
    assert "mom_3m" in names and "logp_l0" not in names and "month_sin" not in names
    psis = [f["psi"] for f in body["features"] if f["psi"] is not None]
    assert psis == sorted(psis, reverse=True)
    assert sum(body["counts"].values()) == len(body["features"])


async def test_drift_needs_sign_in(anon: httpx.AsyncClient) -> None:
    assert (await anon.get("/api/v1/models/drift")).status_code == 401
