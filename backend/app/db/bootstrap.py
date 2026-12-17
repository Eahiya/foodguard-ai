"""First start on a hosting platform with no separate init job (Vercel).

Runs migrations and the seed, then, if the database has no forecasts, loads the Demo
Mode build and model baked into the image and publishes them. It does the same when the
active demo model's files are not in this image (a new image was built with a newly
trained model), so the What-if page always finds the model the forecasts came from. A
Postgres advisory lock makes concurrent cold starts wait for one another instead of
loading twice.
"""

from __future__ import annotations

import logging
import os
import subprocess
import sys

from sqlalchemy import Connection, create_engine, text

LOCK_ID = 4_217_301  # any constant shared by all instances

logger = logging.getLogger("foodguard.bootstrap")


def _unpooled() -> None:
    """Prefer the direct (unpooled) URL a Postgres integration provides: migrations and
    asyncpg's prepared statements do not work through a transaction pooler."""
    for key in ("DATABASE_URL_UNPOOLED", "POSTGRES_URL_NON_POOLING"):
        if os.environ.get(key):
            os.environ["DATABASE_URL"] = os.environ[key]
            return


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    _unpooled()
    from foodguard_ml.db import sync_database_url

    url = sync_database_url()
    if not url:
        sys.exit("bootstrap: DATABASE_URL is not set")
    engine = create_engine(url, pool_pre_ping=True)
    with engine.connect() as conn:
        conn.execute(text("SELECT pg_advisory_lock(:id)"), {"id": LOCK_ID})
        try:
            subprocess.run(["alembic", "upgrade", "head"], check=True)
            subprocess.run([sys.executable, "-m", "app.db.seed"], check=True)
            forecasts = conn.execute(text("SELECT count(*) FROM forecasts")).scalar()
            conn.commit()
            if not forecasts:
                _load_demo()
            elif _active_demo_model_missing(conn):
                logger.info("bootstrap: the active demo model is not in this image; reloading")
                _load_demo()
            else:
                logger.info("bootstrap: %s forecasts present; nothing to load", forecasts)
        finally:
            conn.execute(text("SELECT pg_advisory_unlock(:id)"), {"id": LOCK_ID})
            conn.commit()
    engine.dispose()


def _active_demo_model_missing(conn: Connection) -> bool:
    """True when the active model is a demo model whose files this image does not have."""
    from app.core.errors import AppError
    from app.services.whatif import bundle_dir

    row = conn.execute(
        text("SELECT version, artefact_path FROM model_versions WHERE is_active AND is_demo")
    ).first()
    conn.commit()
    if row is None:
        return False
    try:
        bundle_dir(row.version, row.artefact_path)
    except AppError:
        return True
    return False


def _load_demo() -> None:
    from foodguard_ml import pipeline
    from foodguard_ml.db import get_engine
    from foodguard_ml.evaluation.run import store_replays
    from foodguard_ml.loader import load_build

    logger.info("bootstrap: loading the Demo Mode build and model into the database")
    ml_engine = get_engine()
    result = pipeline.current_build(True)
    logger.info("bootstrap: loaded %s", load_build(ml_engine, result))
    pipeline.cmd_publish(True, activate=True)
    logger.info("bootstrap: %s replay episode(s) stored", store_replays(ml_engine, True))


if __name__ == "__main__":
    main()
