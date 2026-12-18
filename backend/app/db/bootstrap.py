"""First start on a hosting platform with no separate init job (Vercel).

Runs migrations and the seed, then loads the build and model baked into the image (Demo
Mode or real data, following ``DEMO_MODE``) and publishes them when the database has no
forecasts, when ``DEMO_MODE`` was switched, or when the active model's files are not in
this image (a new image came with a newly trained model), so the What-if page always
finds the model the forecasts came from. A Postgres advisory lock makes concurrent cold
starts wait for one another instead of loading twice.
"""

from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
from pathlib import Path

from sqlalchemy import Connection, Engine, create_engine, text

from app.core.config import get_settings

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
            demo = get_settings().demo_mode
            reason = _reload_reason(conn, demo)
            image_mode = _image_mode()
            if reason is not None and image_mode is not None and image_mode != demo:
                logger.error(
                    "bootstrap: %s, but this image holds the %s build: set DEMO_MODE=%s or "
                    "use an image built with MODE=%s; keeping the data already loaded",
                    reason,
                    _mode(image_mode),
                    str(image_mode).lower(),
                    "demo" if demo else "real",
                )
            elif reason is None:
                logger.info("bootstrap: the active model and its data are loaded; nothing to do")
            else:
                logger.info("bootstrap: %s; loading the %s build", reason, _mode(demo))
                _load(demo)
                _drop_other_mode_alerts(conn, demo)
        finally:
            conn.execute(text("SELECT pg_advisory_unlock(:id)"), {"id": LOCK_ID})
            conn.commit()
    engine.dispose()


def _image_mode() -> bool | None:
    """True when the build in this image is Demo Mode, False when real, None if absent."""
    from foodguard_ml import config

    try:
        notes = json.loads((config.PROCESSED_DIR / "build_notes.json").read_text())
    except (OSError, ValueError):
        return None
    return bool(notes.get("mode") == "demo")


def _mode(demo: bool) -> str:
    return "Demo Mode" if demo else "real-data"


def _reload_reason(conn: Connection, demo: bool) -> str | None:
    """Why the build baked into this image must be loaded, or None when it is in place:
    the database has no forecasts, the active model is of the other mode (``DEMO_MODE``
    was switched), or the active model's files are not in this image (a new image came
    with a newly trained model)."""
    from app.core.errors import AppError
    from app.services.whatif import bundle_dir

    forecasts = conn.execute(text("SELECT count(*) FROM forecasts")).scalar()
    row = conn.execute(
        text("SELECT version, artefact_path, is_demo FROM model_versions WHERE is_active")
    ).first()
    conn.commit()
    if not forecasts or row is None:
        return "the database has no forecasts"
    if row.is_demo != demo:
        return f"the active model is a {_mode(row.is_demo)} model and DEMO_MODE says {_mode(demo)}"
    try:
        bundle_dir(row.version, row.artefact_path)
    except AppError:
        return "the active model's files are not in this image"
    return None


def _drop_other_mode_alerts(conn: Connection, demo: bool) -> None:
    """Remove alerts raised from the other mode's forecasts (after a switch, an inbox
    must not keep synthetic warnings next to real ones, or the reverse)."""
    deleted = conn.execute(
        text(
            "DELETE FROM alerts WHERE forecast_id IN (SELECT f.id FROM forecasts f "
            "JOIN model_versions m ON m.id = f.model_version_id WHERE m.is_demo <> :demo)"
        ),
        {"demo": demo},
    ).rowcount
    conn.commit()
    if deleted:
        logger.info("bootstrap: removed %s alert(s) from %s forecasts", deleted, _mode(not demo))


def _load(demo: bool) -> None:
    from foodguard_ml import pipeline
    from foodguard_ml.db import get_engine
    from foodguard_ml.evaluation.run import store_replays
    from foodguard_ml.loader import load_build

    ml_engine = get_engine()
    result = pipeline.current_build(demo)
    logger.info("bootstrap: loaded %s", load_build(ml_engine, result))
    pipeline.cmd_publish(demo, activate=True)
    logger.info("bootstrap: %s replay episode(s) stored", store_replays(ml_engine, demo))
    if not demo:
        logger.info("bootstrap: %s ingestion run(s) imported", import_run_log(ml_engine))


def import_run_log(engine: Engine, path: Path | None = None) -> int:
    """Copy the download log the image was built with (``ml/data/ingestion_runs.jsonl``,
    written when ingestion runs without a database) into ``ingestion_runs``, so the Data
    page shows when each source was fetched. Runs already in the table are skipped."""
    from foodguard_ml.ingest.base import RUN_LOG

    path = path or RUN_LOG
    if not path.exists():
        return 0
    added = 0
    with engine.begin() as conn:
        for line in path.read_text().splitlines():
            if not line.strip():
                continue
            run = json.loads(line)
            seen = conn.execute(
                text("SELECT 1 FROM ingestion_runs WHERE source = :s AND started_at = :t"),
                {"s": run["source"], "t": run["started_at"]},
            ).first()
            if seen:
                continue
            conn.execute(
                text(
                    "INSERT INTO ingestion_runs "
                    "(source, started_at, finished_at, status, rows, error, details) "
                    "VALUES (:source, :started_at, :finished_at, :status, :rows, :error, "
                    "CAST(:details AS jsonb))"
                ),
                {
                    "source": run["source"],
                    "started_at": run["started_at"],
                    "finished_at": run.get("finished_at"),
                    "status": run.get("status", "success"),
                    "rows": run.get("rows") or 0,
                    "error": run.get("error"),
                    "details": json.dumps(run.get("details") or {}),
                },
            )
            added += 1
    return added


if __name__ == "__main__":
    main()
