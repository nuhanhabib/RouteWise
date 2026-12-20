-- Least-privilege runtime role for RouteWise on Neon (or any PostgreSQL).
--
-- Run this as the database owner (on Neon, the default "neondb_owner" role) AFTER the
-- first deploy has run migrations, so the tables already exist. Replace the password
-- with a long random value; never commit the real one.
--
-- The owner role keeps the right to change the schema and is used only for migrations
-- (DATABASE_MIGRATION_URL). The app serves requests as routewise_app (DATABASE_URL),
-- which can read and write rows but cannot create, alter or drop anything.

CREATE ROLE routewise_app WITH LOGIN PASSWORD 'REPLACE-WITH-A-LONG-RANDOM-PASSWORD'
  NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION;

GRANT CONNECT ON DATABASE neondb TO routewise_app;
GRANT USAGE ON SCHEMA public TO routewise_app;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;

GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO routewise_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO routewise_app;

-- Tables added by future migrations get the same rights automatically.
ALTER DEFAULT PRIVILEGES IN SCHEMA public
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO routewise_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public
  GRANT USAGE, SELECT ON SEQUENCES TO routewise_app;

-- The audit log is append-only. The application never edits or deletes entries, and
-- with these revoked a compromised app server cannot rewrite history either.
REVOKE UPDATE, DELETE, TRUNCATE ON audit_auditlog FROM routewise_app;
