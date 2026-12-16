"""Auth flow, cookies, refresh rotation with reuse detection, CSRF and role permissions."""

from __future__ import annotations

import httpx
import pytest

from tests.api.conftest import LoginAs
from tests.conftest import EMAILS, PASSWORDS


async def test_login_sets_httponly_cookies_and_me_works(anon: httpx.AsyncClient) -> None:
    r = await anon.post(
        "/api/v1/auth/login", json={"email": EMAILS["analyst"], "password": PASSWORDS["analyst"]}
    )
    assert r.status_code == 200
    body = r.json()
    assert body["user"]["role"] == "analyst" and body["csrf_token"]
    cookies = r.headers.get_list("set-cookie")
    access = next(c for c in cookies if c.startswith("fg_access="))
    refresh = next(c for c in cookies if c.startswith("fg_refresh="))
    csrf = next(c for c in cookies if c.startswith("fg_csrf="))
    assert "HttpOnly" in access and "HttpOnly" in refresh and "HttpOnly" not in csrf
    assert "samesite=lax" in access.lower() and "Path=/api/v1/auth" in refresh
    me = await anon.get("/api/v1/auth/me")
    assert me.status_code == 200 and me.json()["user"]["email"] == EMAILS["analyst"]
    assert me.json()["csrf_token"] == body["csrf_token"]


async def test_login_rejects_bad_credentials_without_saying_which(
    anon: httpx.AsyncClient,
) -> None:
    wrong_pw = await anon.post(
        "/api/v1/auth/login", json={"email": EMAILS["viewer"], "password": "nope-nope-nope"}
    )
    no_user = await anon.post(
        "/api/v1/auth/login", json={"email": "ghost@example.org", "password": "nope-nope-nope"}
    )
    assert wrong_pw.status_code == no_user.status_code == 401
    assert wrong_pw.json() == no_user.json()
    assert wrong_pw.json()["error"]["code"] == "invalid_credentials"


async def test_validation_errors_use_standard_format(anon: httpx.AsyncClient) -> None:
    r = await anon.post("/api/v1/auth/login", json={"email": "not-an-email", "password": "x"})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "validation_error"
    r = await anon.post(
        "/api/v1/auth/register", json={"email": "a@example.org", "password": "short"}
    )
    assert r.status_code == 422


async def test_unauthenticated_requests_are_rejected(anon: httpx.AsyncClient) -> None:
    r = await anon.get("/api/v1/auth/me")
    assert r.status_code == 401 and r.json()["error"]["code"] == "unauthorized"
    anon.cookies.set("fg_access", "garbage")
    assert (await anon.get("/api/v1/auth/me")).status_code == 401


async def test_register_creates_viewer_and_rejects_duplicates(anon: httpx.AsyncClient) -> None:
    payload = {"email": "New.User@Example.org", "password": "a-long-password-1", "full_name": "N"}
    r = await anon.post("/api/v1/auth/register", json=payload)
    assert r.status_code == 201
    user = r.json()["user"]
    assert (user["email"], user["role"]) == ("new.user@example.org", "viewer")
    dup = await anon.post("/api/v1/auth/register", json=payload)
    assert dup.status_code == 409 and dup.json()["error"]["code"] == "email_taken"


async def test_refresh_rotates_and_detects_reuse(anon: httpx.AsyncClient) -> None:
    login = await anon.post(
        "/api/v1/auth/login", json={"email": EMAILS["viewer"], "password": PASSWORDS["viewer"]}
    )
    csrf = login.json()["csrf_token"]
    old_refresh = anon.cookies.get("fg_refresh", path="/api/v1/auth")
    r = await anon.post("/api/v1/auth/refresh", headers={"X-CSRF-Token": csrf})
    assert r.status_code == 200
    new_csrf = r.json()["csrf_token"]
    new_refresh = anon.cookies.get("fg_refresh", path="/api/v1/auth")
    assert new_refresh and new_refresh != old_refresh

    # Replaying the old (rotated) token revokes the whole family.
    thief = httpx.AsyncClient(transport=anon._transport, base_url="http://testserver")
    thief.cookies.set("fg_refresh", old_refresh or "", path="/api/v1/auth")
    thief.cookies.set("fg_csrf", "t")
    replay = await thief.post("/api/v1/auth/refresh", headers={"X-CSRF-Token": "t"})
    await thief.aclose()
    assert replay.status_code == 401 and replay.json()["error"]["code"] == "session_expired"
    legit = await anon.post("/api/v1/auth/refresh", headers={"X-CSRF-Token": new_csrf})
    assert legit.status_code == 401


async def test_logout_revokes_refresh_token(viewer: httpx.AsyncClient) -> None:
    token = viewer.cookies.get("fg_refresh", path="/api/v1/auth")
    r = await viewer.post("/api/v1/auth/logout")
    assert r.status_code == 204
    viewer.cookies.set("fg_refresh", token or "", path="/api/v1/auth")
    viewer.cookies.set("fg_csrf", viewer.headers["X-CSRF-Token"])
    again = await viewer.post("/api/v1/auth/refresh")
    assert again.status_code == 401


async def test_csrf_required_for_cookie_authenticated_writes(
    analyst: httpx.AsyncClient,
) -> None:
    rule = {"name": "x", "threshold": 0.5, "horizon": 3}
    no_header = await analyst.post("/api/v1/alert-rules", json=rule, headers={"X-CSRF-Token": ""})
    assert no_header.status_code == 403 and no_header.json()["error"]["code"] == "csrf_failed"
    wrong = await analyst.post("/api/v1/alert-rules", json=rule, headers={"X-CSRF-Token": "x"})
    assert wrong.status_code == 403
    ok = await analyst.post("/api/v1/alert-rules", json=rule)
    assert ok.status_code == 201


async def test_bearer_token_works_without_csrf(anon: httpx.AsyncClient) -> None:
    from app.core.security import create_access_token

    r = await anon.get("/api/v1/auth/me", headers={"Authorization": "Bearer nope"})
    assert r.status_code == 401
    me = await anon.post(
        "/api/v1/auth/login", json={"email": EMAILS["admin"], "password": PASSWORDS["admin"]}
    )
    uid = me.json()["user"]["id"]
    anon.cookies.clear()
    token = create_access_token(uid, "admin")
    r = await anon.get("/api/v1/users", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200


@pytest.mark.parametrize(
    ("role", "path", "allowed"),
    [
        ("viewer", "/api/v1/users", False),
        ("analyst", "/api/v1/users", False),
        ("admin", "/api/v1/users", True),
        ("viewer", "/api/v1/audit-log", False),
        ("admin", "/api/v1/audit-log", True),
        ("viewer", "/api/v1/alerts", False),
        ("analyst", "/api/v1/alerts", True),
        ("viewer", "/api/v1/export/forecasts.csv", False),
        ("analyst", "/api/v1/export/forecasts.csv", True),
        ("viewer", "/api/v1/countries", True),
    ],
)
async def test_role_permissions(login_as: LoginAs, role: str, path: str, allowed: bool) -> None:
    client = await login_as(role)
    r = await client.get(path)
    assert (r.status_code == 200) is allowed, r.text
    if not allowed:
        assert r.status_code == 403 and r.json()["error"]["code"] == "forbidden"


async def test_admin_can_change_roles_and_is_audited(
    admin: httpx.AsyncClient, login_as: LoginAs
) -> None:
    users = (await admin.get("/api/v1/users", params={"q": "viewer@"})).json()
    assert users["total"] == 1
    viewer_id = users["items"][0]["id"]
    r = await admin.patch(f"/api/v1/users/{viewer_id}", json={"role": "analyst"})
    assert r.status_code == 200 and r.json()["role"] == "analyst"
    r = await admin.patch(f"/api/v1/users/{viewer_id}", json={"role": "viewer"})
    assert r.status_code == 200
    bad = await admin.patch(f"/api/v1/users/{viewer_id}", json={"role": "root"})
    assert bad.status_code == 422
    missing = await admin.patch("/api/v1/users/999999", json={"role": "viewer"})
    assert missing.status_code == 404
    log = (await admin.get("/api/v1/audit-log", params={"action": "user."})).json()
    assert log["total"] >= 2 and log["items"][0]["user_email"] == EMAILS["admin"]
    assert log["items"][0]["details"]["after"] == {"role": "viewer"}


async def test_admin_cannot_lock_themselves_out(admin: httpx.AsyncClient) -> None:
    me = (await admin.get("/api/v1/auth/me")).json()["user"]
    r = await admin.patch(f"/api/v1/users/{me['id']}", json={"role": "viewer"})
    assert r.status_code == 409
    r = await admin.patch(f"/api/v1/users/{me['id']}", json={"is_active": False})
    assert r.status_code == 409


async def test_deactivated_user_loses_access(
    admin: httpx.AsyncClient, anon: httpx.AsyncClient
) -> None:
    created = await anon.post(
        "/api/v1/auth/register",
        json={"email": "temp@example.org", "password": "temporary-password-1"},
    )
    uid = created.json()["user"]["id"]
    assert (await anon.get("/api/v1/auth/me")).status_code == 200
    r = await admin.patch(f"/api/v1/users/{uid}", json={"is_active": False})
    assert r.status_code == 200 and r.json()["is_active"] is False
    assert (await anon.get("/api/v1/auth/me")).status_code == 401
    login = await anon.post(
        "/api/v1/auth/login", json={"email": "temp@example.org", "password": "temporary-password-1"}
    )
    assert login.status_code == 401


async def test_login_is_rate_limited(
    anon: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "rate_limit_auth", "3/minute")
    codes = [
        (
            await anon.post(
                "/api/v1/auth/login", json={"email": "x@example.org", "password": "wrong-wrong"}
            )
        ).status_code
        for _ in range(5)
    ]
    assert codes[:3] == [401, 401, 401] and codes[-1] == 429
    r = await anon.post("/api/v1/auth/login", json={"email": "x@example.org", "password": "w"})
    assert r.json()["error"]["code"] == "rate_limited"
