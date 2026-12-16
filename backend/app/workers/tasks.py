"""Pipeline jobs run by the Celery worker, triggered by Beat or by an admin.

* ``foodguard.ingest`` (monthly): ingest → build (load into Postgres) → publish the
  current bundle on the new data, then clear the response cache and check alert rules.
* ``foodguard.evaluate``: the back-test alone, attaching its metrics to the published
  versions trained on the same data. Queued once by ``init`` on a fresh install, where
  forecasts are published at once and the back-test (several minutes) runs afterwards.
* ``foodguard.retrain`` (quarterly): evaluate (rolling back-test) → train → publish the
  new version *without* activating it. An admin compares its metrics and promotes it.
  Evaluation runs first so the saved bundle carries the back-test metrics for its data.

Each step reports progress (``state=PROGRESS``, ``meta={step, steps, name}``), which
``GET /jobs/{id}`` returns.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from typing import Any

from app.core import cache
from app.core.config import get_settings
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)

Step = tuple[str, Callable[[], Any]]
Reporter = Callable[[dict[str, Any]], None]


def run_steps(steps: list[Step], report: Reporter) -> dict[str, Any]:
    """Run steps in order, reporting progress before each; stops at the first error."""
    done: list[str] = []
    for i, (name, fn) in enumerate(steps, start=1):
        report({"step": i, "steps": len(steps), "name": name, "done": list(done)})
        logger.info("Job step %d/%d: %s", i, len(steps), name)
        fn()
        done.append(name)
    return {"steps": done}


def _after_publish() -> None:
    """Clear cached responses and check alert rules against the new forecasts."""
    from app.db.session import standalone_session
    from app.services import alerts

    cache.invalidate_sync()

    async def _evaluate() -> int:
        async with standalone_session() as session:
            return await alerts.evaluate(session)

    created = asyncio.run(_evaluate())
    logger.info("Alert rules checked: %d new alerts", created)


def ingest_steps(demo: bool) -> list[Step]:
    from foodguard_ml import pipeline

    return [
        ("ingest", lambda: pipeline.cmd_ingest(demo, "all")),
        ("build", lambda: pipeline.cmd_build(demo, load_db=True)),
        ("publish", lambda: pipeline.cmd_publish(demo, activate=False)),
        ("alerts", _after_publish),
    ]


def retrain_steps(demo: bool, trials: int | None) -> list[Step]:
    from foodguard_ml import pipeline

    return [
        ("evaluate", lambda: pipeline.cmd_evaluate(demo, trials)),
        ("train", lambda: pipeline.cmd_train(demo, "all", trials)),
        ("publish", lambda: pipeline.cmd_publish(demo, activate=False)),
        ("refresh", cache.invalidate_sync),
    ]


def _reporter(task: Any) -> Reporter:
    def report(meta: dict[str, Any]) -> None:
        if task.request.id:
            task.update_state(state="PROGRESS", meta=meta)

    return report


@celery_app.task(name="foodguard.ingest", bind=True)  # type: ignore[untyped-decorator]
def ingest(self: Any, demo: bool | None = None) -> dict[str, Any]:
    """Monthly: refresh data and forecasts with the current model."""
    mode = get_settings().demo_mode if demo is None else demo
    return run_steps(ingest_steps(mode), _reporter(self)) | {"demo": mode}


@celery_app.task(name="foodguard.retrain", bind=True)  # type: ignore[untyped-decorator]
def retrain(self: Any, demo: bool | None = None, trials: int | None = None) -> dict[str, Any]:
    """Quarterly: back-test, train a new version and publish it for review."""
    mode = get_settings().demo_mode if demo is None else demo
    return run_steps(retrain_steps(mode, trials), _reporter(self)) | {"demo": mode}


EVALUATE_LOCK = "fg:job:evaluate"


def evaluate_steps(demo: bool, trials: int | None) -> list[Step]:
    from foodguard_ml import pipeline

    return [
        ("evaluate", lambda: pipeline.cmd_evaluate(demo, trials, write_docs=False)),
        ("refresh", cache.invalidate_sync),
    ]


@celery_app.task(name="foodguard.evaluate", bind=True)  # type: ignore[untyped-decorator]
def evaluate(self: Any, demo: bool | None = None, trials: int | None = None) -> dict[str, Any]:
    """Back-test only; the report in docs/ is not rewritten (that is `make evaluate`)."""
    mode = get_settings().demo_mode if demo is None else demo
    return run_steps(evaluate_steps(mode, trials), _reporter(self)) | {"demo": mode}


def queue_first_evaluation() -> bool:
    """Queue one back-test if the active model has no metrics yet (used by ``init``).

    A Redis key stops repeated container starts from queueing it again while it runs.
    """
    import redis
    from sqlalchemy import create_engine, text

    url = get_settings().database_url.replace("+asyncpg", "+psycopg")
    engine = create_engine(url)
    with engine.connect() as conn:
        empty = conn.execute(
            text("select metrics = '{}'::jsonb from model_versions where is_active")
        ).scalar()
    engine.dispose()
    if not empty:
        return False
    client = redis.Redis.from_url(get_settings().redis_url)
    if not client.set(EVALUATE_LOCK, "1", nx=True, ex=4 * 3600):
        return False
    evaluate.delay()
    return True
