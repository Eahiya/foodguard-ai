"""Celery application shared by the `worker` and `beat` services.

Beat schedule (UTC; minutes are off the hour so runs don't pile up at :00):

* ``foodguard.ingest`` monthly, on day 5 at 02:17: most sources publish the previous
  month's data in its first days.
* ``foodguard.retrain`` quarterly, on 1 January/April/July/October at 03:41.
"""

from celery import Celery
from celery.schedules import crontab

from app.core.config import get_settings

settings = get_settings()

BEAT_SCHEDULE = {
    "monthly-ingest": {
        "task": "foodguard.ingest",
        "schedule": crontab(minute="17", hour="2", day_of_month="5"),
    },
    "quarterly-retrain": {
        "task": "foodguard.retrain",
        "schedule": crontab(minute="41", hour="3", day_of_month="1", month_of_year="1,4,7,10"),
    },
}

celery_app = Celery(
    "foodguard",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=["app.workers.tasks"],
)
celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    result_extended=True,
    result_expires=60 * 60 * 24 * 30,
    # Pipeline jobs are long and CPU-bound: one at a time per worker process.
    worker_prefetch_multiplier=1,
    task_acks_late=True,
    # Redis re-delivers unacknowledged tasks after this; a retrain can take a while.
    broker_transport_options={"visibility_timeout": 6 * 3600},
    beat_schedule=BEAT_SCHEDULE,
)


@celery_app.task(name="foodguard.ping")  # type: ignore[untyped-decorator]
def ping() -> str:
    """Trivial task used to check that the worker is consuming the queue."""
    return "pong"
