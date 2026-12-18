"""Guest access: a shared, read-only viewer session without an account."""

from __future__ import annotations

import httpx
import pytest

from app.services.auth import GUEST_EMAIL


async def test_guest_reads_like_a_viewer(anon: httpx.AsyncClient) -> None:
    r = await anon.post("/api/v1/auth/guest")
    assert r.status_code == 200
    user = r.json()["user"]
    assert user["is_guest"] is True and user["role"] == "viewer" and user["email"] == GUEST_EMAIL
    assert (await anon.get("/api/v1/overview", params={"commodity": "rice"})).status_code == 200
    me = (await anon.get("/api/v1/auth/me")).json()
    assert me["user"]["is_guest"] is True
    # Viewer limits still apply.
    assert (await anon.get("/api/v1/users")).status_code == 403


async def test_guest_cannot_write_feedback(anon: httpx.AsyncClient) -> None:
    r = await anon.post("/api/v1/auth/guest")
    csrf = r.json()["csrf_token"]
    fb = await anon.post(
        "/api/v1/feedback",
        json={"forecast_id": 1, "verdict": "useful"},
        headers={"X-CSRF-Token": csrf},
    )
    assert fb.status_code == 403 and fb.json()["error"]["code"] == "guest_read_only"


async def test_nobody_signs_in_as_the_guest_with_a_password(anon: httpx.AsyncClient) -> None:
    await anon.post("/api/v1/auth/guest")  # make sure the account exists
    r = await anon.post("/api/v1/auth/login", json={"email": GUEST_EMAIL, "password": "x" * 12})
    assert r.status_code == 401


async def test_guest_access_can_be_turned_off(
    anon: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "allow_guest", False)
    r = await anon.post("/api/v1/auth/guest")
    assert r.status_code == 403 and r.json()["error"]["code"] == "guest_closed"
