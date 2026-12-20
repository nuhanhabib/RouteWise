#!/bin/sh
# Container entry point for the web service.
#
# Migrations run first. When DATABASE_MIGRATION_URL is set, they connect as that
# (schema-owning) role, so the role the app serves requests with never needs
# permission to create or alter tables. Set RUN_MIGRATIONS=false to skip them.
set -eu

if [ "${RUN_MIGRATIONS:-true}" = "true" ]; then
  DATABASE_URL="${DATABASE_MIGRATION_URL:-$DATABASE_URL}" python manage.py migrate --noinput
fi

exec gunicorn config.wsgi:application \
  --bind "0.0.0.0:${PORT:-8000}" \
  --workers "${WEB_CONCURRENCY:-2}" \
  --access-logfile - \
  --forwarded-allow-ips="*"
