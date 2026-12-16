"""Optional database access for the ML package.

The ML package does not define tables: the backend's Alembic migrations own the schema.
Here we only *reflect* existing tables by name, so the two never drift apart. When no
database is reachable (notebooks, unit tests, offline runs), callers get ``None`` and
fall back to local files.
"""

from __future__ import annotations

import logging
import os
from functools import lru_cache

from sqlalchemy import Engine, MetaData, Table, create_engine, text

logger = logging.getLogger(__name__)


def sync_database_url(url: str | None = None) -> str | None:
    """Turn the app's database URL into a psycopg (sync) URL.

    Accepts the app's async form (``postgresql+asyncpg://``) and the plain forms that
    hosting platforms hand out (``postgresql://`` and ``postgres://``).
    """
    url = url or os.getenv("DATABASE_URL")
    if not url:
        return None
    for prefix in ("postgresql+asyncpg://", "postgresql://", "postgres://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix) :]
    return url


@lru_cache
def get_engine(url: str | None = None) -> Engine | None:
    """A connected engine, or None if no database is configured or reachable."""
    sync_url = sync_database_url(url)
    if not sync_url:
        return None
    try:
        engine = create_engine(sync_url, pool_pre_ping=True, connect_args={"connect_timeout": 3})
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return engine
    except Exception as exc:  # noqa: BLE001 - any failure means "no database"
        logger.warning("Database not reachable (%s); using local files only", exc)
        return None


def reflect(engine: Engine, name: str) -> Table | None:
    """Reflect one table created by the backend's migrations, or None if it is missing."""
    try:
        return Table(name, MetaData(), autoload_with=engine)
    except Exception:  # noqa: BLE001
        logger.warning("Table %s not found; run `make migrate` first", name)
        return None
