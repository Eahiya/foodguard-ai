"""Celery application shared by the `worker` and `beat` services.

Phase 0 only defines a `ping` task; ingestion and retraining tasks and the Beat
schedule are added in Phase 4.
"""

from celery import Celery

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery("foodguard", broker=settings.redis_url, backend=settings.redis_url)
celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    beat_schedule={},
)


@celery_app.task(name="foodguard.ping")  # type: ignore[untyped-decorator]
def ping() -> str:
    """Trivial task used to check that the worker is consuming the queue."""
    return "pong"
