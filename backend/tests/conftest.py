"""Test fixtures. Database tests run against a throwaway Postgres database.

The server is found via ``TEST_DATABASE_URL`` (or ``DATABASE_URL``); a fresh database is
created per test session, migrated to head, and dropped afterwards. Without a reachable
server the database tests are skipped, unless ``REQUIRE_DB_TESTS=1`` (set in CI), in
which case they fail.
"""

from __future__ import annotations

import os
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

BACKEND_DIR = Path(__file__).resolve().parent.parent

# The rate limiter picks its storage when ``app.core.ratelimit`` is first imported, so
# tests must choose in-memory storage before any app module is imported (CI has no Redis).
os.environ.setdefault("RATE_LIMIT_STORAGE", "memory://")
os.environ.setdefault("CACHE_BACKEND", "memory")


def _server_url() -> str:
    return os.getenv(
        "TEST_DATABASE_URL",
        os.getenv(
            "DATABASE_URL", "postgresql+asyncpg://foodguard:foodguard@localhost:5432/foodguard"
        ),
    )


def _sync(url: str) -> str:
    return url.replace("+asyncpg", "+psycopg")


def alembic_config(url: str) -> Config:
    """Alembic config pointing at ``url`` (async URL)."""
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", url)
    return cfg


def _clear_caches() -> None:
    from app.core.config import get_settings
    from app.db.session import get_engine, get_sessionmaker
    from foodguard_ml import db as ml_db

    for fn in (get_settings, get_engine, get_sessionmaker, ml_db.get_engine):
        fn.cache_clear()


@contextmanager
def fresh_database(prefix: str = "foodguard_test") -> Iterator[str]:
    """Create a database, migrate it to head, yield its async URL, then drop it."""
    server = make_url(_server_url())
    admin_url = _sync(server.set(database="postgres").render_as_string(hide_password=False))
    name = f"{prefix}_{uuid.uuid4().hex[:8]}"
    try:
        admin = create_engine(
            admin_url, isolation_level="AUTOCOMMIT", connect_args={"connect_timeout": 3}
        )
        with admin.connect() as conn:
            conn.execute(text(f'CREATE DATABASE "{name}"'))
    except Exception as exc:  # noqa: BLE001
        if os.getenv("REQUIRE_DB_TESTS") == "1":
            raise
        pytest.skip(f"Postgres not reachable for database tests: {exc}")
    url = server.set(database=name).render_as_string(hide_password=False)
    command.upgrade(alembic_config(url), "head")
    try:
        yield url
    finally:
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        admin.dispose()


@pytest.fixture(scope="session")
def database_url() -> Iterator[str]:
    """A fresh, empty (migrated) database for the whole session."""
    with fresh_database() as url:
        yield url


@pytest.fixture
def db_env(database_url: str, monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    """Point the app settings and the ML package at the test database."""
    monkeypatch.setenv("DATABASE_URL", database_url)
    _clear_caches()
    yield database_url
    _clear_caches()


@pytest.fixture
def sync_engine(database_url: str):  # type: ignore[no-untyped-def]
    engine = create_engine(_sync(database_url))
    yield engine
    engine.dispose()


# --- API tests --------------------------------------------------------------------------
#
# One populated database per session: seeded users, a short demo build, a quickly trained
# model bundle (artefacts in a temporary folder) and its published forecasts.

PASSWORDS = {
    "admin": "admin-test-password",
    "analyst": "analyst-test-password",
    "viewer": "viewer-test-password",
}
EMAILS = {
    "admin": "admin@foodguard.local",
    "analyst": "analyst@foodguard.local",
    "viewer": "viewer@foodguard.local",
}
API_ENV = {
    "ADMIN_EMAIL": EMAILS["admin"],
    "ADMIN_PASSWORD": PASSWORDS["admin"],
    "ANALYST_PASSWORD": PASSWORDS["analyst"],
    "VIEWER_PASSWORD": PASSWORDS["viewer"],
    "JWT_SECRET": "test-secret-that-is-long-enough-for-hs256-0123456789",
    "RATE_LIMIT_STORAGE": "memory://",
    "CACHE_BACKEND": "memory",
    "ENVIRONMENT": "test",
    "FRONTEND_ORIGIN": "http://testserver",
}


@pytest.fixture(scope="session")
def api_database(tmp_path_factory: pytest.TempPathFactory) -> Iterator[dict[str, object]]:
    """A populated database for API tests; yields its URL and the published version."""
    import asyncio
    import dataclasses

    from foodguard_ml import config
    from foodguard_ml.harmonise.build import build_demo
    from foodguard_ml.ingest.base import ingestion_run
    from foodguard_ml.loader import load_build
    from foodguard_ml.models import registry
    from foodguard_ml.models.bundle import train_bundle
    from foodguard_ml.publish import publish

    artefacts = tmp_path_factory.mktemp("artefacts")
    with fresh_database("foodguard_api") as url, pytest.MonkeyPatch.context() as mp:
        for key, value in {**API_ENV, "DATABASE_URL": url}.items():
            mp.setenv(key, value)
        mp.setattr(config, "ARTEFACTS_DIR", artefacts)
        _clear_caches()
        from app.db import seed

        asyncio.run(seed.run())
        from foodguard_ml.db import get_engine

        engine = get_engine()
        assert engine is not None
        with ingestion_run("demo") as run:
            build = build_demo(end_month="2018-12")
            run.rows = load_build(engine, build)["panel_monthly"]
        cfg = dataclasses.replace(config.BACKTEST, tune_trials=0)
        bundle = train_bundle(build, cfg, params={"n_estimators": 80})
        path = registry.save(bundle)
        publish(engine, bundle, build, path, activate=True)
        engine.dispose()
        _clear_caches()
        yield {
            "url": url,
            "version": bundle.metadata["version"],
            "artefacts": artefacts,
            "build": build,
            "bundle": bundle,
            "bundle_path": path,
        }
    _clear_caches()
