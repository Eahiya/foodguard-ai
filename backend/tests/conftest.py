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
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

BACKEND_DIR = Path(__file__).resolve().parent.parent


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


@pytest.fixture(scope="session")
def database_url() -> Iterator[str]:
    """Create a fresh database, migrate it to head, yield its async URL, then drop it."""
    server = make_url(_server_url())
    admin_url = _sync(server.set(database="postgres").render_as_string(hide_password=False))
    name = f"foodguard_test_{uuid.uuid4().hex[:8]}"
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
