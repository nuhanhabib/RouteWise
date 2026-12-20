#!/bin/sh
# Container entry point for the background worker. --beat runs the scheduler inside
# the worker, which is right for a single worker; run beat separately if you scale out.
set -eu

exec celery -A config worker --beat --schedule /tmp/celerybeat-schedule \
  --loglevel=info --concurrency="${CELERY_CONCURRENCY:-2}"
