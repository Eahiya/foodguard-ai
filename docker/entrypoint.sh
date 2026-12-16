#!/bin/sh
# Start one FoodGuard role: api | worker | beat. Any other command is run as-is.
set -e

case "$1" in
  api)
    # Phase 1 adds: alembic upgrade head && python -m app.db.seed (+ demo pipeline)
    exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --no-access-log
    ;;
  worker)
    exec celery -A app.workers.celery_app:celery_app worker --loglevel=INFO --concurrency=2
    ;;
  beat)
    exec celery -A app.workers.celery_app:celery_app beat --loglevel=INFO --schedule=/tmp/celerybeat-schedule
    ;;
  *)
    exec "$@"
    ;;
esac
