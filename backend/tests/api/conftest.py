"""HTTP clients against the app, backed by the populated session database."""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any

import httpx
import pytest

from tests.conftest import API_ENV, EMAILS, PASSWORDS, _clear_caches

LoginAs = Callable[[str], Awaitable[httpx.AsyncClient]]


@pytest.fixture
async def app(api_database: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[Any]:
    from foodguard_ml import config

    for key, value in {**API_ENV, "DATABASE_URL": str(api_database["url"])}.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setattr(config, "ARTEFACTS_DIR", api_database["artefacts"])
    _clear_caches()
    from app.core import cache
    from app.core.ratelimit import limiter
    from app.main import create_app

    cache.reset()
    limiter.reset()
    application = create_app()
    yield application
    from app.db.session import get_engine

    await get_engine().dispose()
    _clear_caches()


@pytest.fixture
async def anon(app: Any) -> AsyncIterator[httpx.AsyncClient]:
    """A client with no session."""
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield client


@pytest.fixture
async def login_as(app: Any) -> AsyncIterator[LoginAs]:
    """Factory: a signed-in client for a role, with the CSRF header preset."""
    clients: list[httpx.AsyncClient] = []

    async def _login(role: str) -> httpx.AsyncClient:
        client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://testserver"
        )
        clients.append(client)
        r = await client.post(
            "/api/v1/auth/login", json={"email": EMAILS[role], "password": PASSWORDS[role]}
        )
        assert r.status_code == 200, r.text
        client.headers["X-CSRF-Token"] = r.json()["csrf_token"]
        return client

    yield _login
    for client in clients:
        await client.aclose()


@pytest.fixture
async def viewer(login_as: LoginAs) -> httpx.AsyncClient:
    return await login_as("viewer")


@pytest.fixture
async def analyst(login_as: LoginAs) -> httpx.AsyncClient:
    return await login_as("analyst")


@pytest.fixture
async def admin(login_as: LoginAs) -> httpx.AsyncClient:
    return await login_as("admin")
