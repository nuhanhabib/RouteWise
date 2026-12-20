#!/bin/sh
# Runs once, when the database volume is first created.
# The application connects as a dedicated non-superuser role rather than the
# container's superuser. CREATEDB is granted only so the test suite can create its
# throwaway test database; production roles do not get it (see docs/deployment.md).
set -eu

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres <<SQL
CREATE ROLE "${APP_DB_USER}" LOGIN PASSWORD '${APP_DB_PASSWORD}'
  NOSUPERUSER NOCREATEROLE CREATEDB NOREPLICATION;
CREATE DATABASE "${APP_DB_NAME}" OWNER "${APP_DB_USER}";
REVOKE ALL ON DATABASE "${APP_DB_NAME}" FROM PUBLIC;
SQL
