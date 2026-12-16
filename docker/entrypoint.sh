#!/bin/sh
# Start one FoodGuard role: init | api | worker | beat | all. Any other command is run as-is.
#
# The container starts as root only to pick a user: it then drops to the owner of the
# bind-mounted ml/data folder, so files written there belong to you on the host (Linux).
# If that folder is owned by root (e.g. the host user is root), it keeps running as root.
set -e

DATA_DIR=/srv/ml/data

# Hosting platforms give a service one persistent volume: with FOODGUARD_STATE_DIR set to
# its mount point, ml/data, ml/artefacts and ml/mlruns live there (see README, Deploy).
if [ -n "$FOODGUARD_STATE_DIR" ] && [ "$(id -u)" = "0" ] && [ -z "$FOODGUARD_PRIVS_DROPPED" ]; then
  for d in data artefacts mlruns; do
    mkdir -p "$FOODGUARD_STATE_DIR/$d"
    if [ ! -L "/srv/ml/$d" ]; then
      [ -d "/srv/ml/$d" ] && cp -an "/srv/ml/$d/." "$FOODGUARD_STATE_DIR/$d/"
      rm -rf "/srv/ml/$d"
      ln -s "$FOODGUARD_STATE_DIR/$d" "/srv/ml/$d"
    fi
  done
fi

if [ "$(id -u)" = "0" ] && [ -z "$FOODGUARD_PRIVS_DROPPED" ]; then
  owner_uid=$(stat -c %u "$DATA_DIR" 2>/dev/null || echo 0)
  owner_gid=$(stat -c %g "$DATA_DIR" 2>/dev/null || echo 0)
  if [ "$owner_uid" != "0" ]; then
    export FOODGUARD_PRIVS_DROPPED=1 HOME=/tmp
    exec setpriv --reuid="$owner_uid" --regid="$owner_gid" --clear-groups "$0" "$@"
  fi
fi

is_true() { case "$(echo "$1" | tr '[:upper:]' '[:lower:]')" in 1|true|yes) return 0;; *) return 1;; esac; }

case "$1" in
  init)
    # One-shot: migrations, seed, and (Demo Mode or empty database) the demo pipeline.
    alembic upgrade head
    python -m app.db.seed
    counts=$(python -c "
from foodguard_ml.db import get_engine
from sqlalchemy import text
e = get_engine()
with e.connect() as c:
    print(*(c.execute(text(f'select count(*) from {t}')).scalar() for t in ('panel_monthly', 'forecasts')))
")
    panel_rows=${counts% *}
    forecast_rows=${counts#* }
    if [ "$panel_rows" != "0" ] && [ "$forecast_rows" != "0" ]; then
      echo "init: data and forecasts present ($panel_rows panel rows, $forecast_rows forecasts); nothing to build"
    elif is_true "${DEMO_MODE:-true}" || [ "$panel_rows" = "0" ]; then
      # Build the synthetic panel, train the models and publish forecasts. The back-test
      # (pipeline evaluate, several minutes) is not run here: see docs/EVALUATION_DEMO.md.
      echo "init: running the Demo Mode pipeline (panel rows=$panel_rows, forecasts=$forecast_rows)"
      python -m foodguard_ml.pipeline --demo all --load-db --skip-evaluate
    else
      echo "init: real data loaded but no forecasts yet: run 'make train publish' (or the admin retrain job)"
    fi
    # Model metrics come from the back-test, which takes several minutes: on a fresh
    # install the worker runs it in the background (the Models page shows progress).
    python -c "
from app.workers.tasks import queue_first_evaluation
print('init: back-test queued for the worker' if queue_first_evaluation() else 'init: model metrics present')
" || echo "init: could not queue the back-test (run 'make evaluate')"
    ;;
  api)
    exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --proxy-headers --no-access-log
    ;;
  all)
    # One container for a small deployment on a hosting platform: init, then the worker
    # with the scheduler embedded (-B) in the background and the API in the foreground.
    "$0" init
    celery -A app.workers.celery_app:celery_app worker -B --loglevel=INFO --concurrency=1 \
      --schedule=/tmp/celerybeat-schedule &
    exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --proxy-headers --no-access-log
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
