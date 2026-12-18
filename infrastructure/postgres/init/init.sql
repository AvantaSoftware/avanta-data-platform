-- =============================================================================================
-- Avanta · Idempotent PostgreSQL initialisation (one instance, three logical databases)
--
-- Runs on every `docker compose up` from the postgres-init service, as superuser.
-- It only CREATES what is missing and adjusts privileges: it never drops databases, schemas,
-- tables or data. Passwords are read from the environment with \getenv (never on the command line).
--
--   Database           Owner                Purpose
--   avanta_analytics   avanta_analytics     Data platform (processing role)
--   avanta_core        avanta_core          Main backend: empty, no tables or migrations
--   airflow_metadata   airflow              Airflow metadata and Celery result backend
--
--   Role               Access
--   postgres           Administrator (superuser); initialisation and operations only
--   avanta_analytics   Processing: owner of avanta_analytics and its schemas
--   avanta_serving_ro  Data Serving: SELECT on business and metadata; read-only session
--   airflow            Owner of airflow_metadata
--   avanta_core        Reserved for the backend: owner of avanta_core
--
-- The legacy avanta_product database (and its role) is left untouched: pending a decision.
-- =============================================================================================
\set ON_ERROR_STOP on
\set QUIET on

\getenv analytics_db       ANALYTICS_DB_NAME
\getenv analytics_user     ANALYTICS_DB_USER
\getenv analytics_password ANALYTICS_DB_PASSWORD
\getenv serving_user       SERVING_DB_USER
\getenv serving_password   SERVING_DB_PASSWORD
\getenv serving_timeout    SERVING_DB_STATEMENT_TIMEOUT
\getenv serving_conn_limit SERVING_DB_CONNECTION_LIMIT
\getenv core_db            CORE_DB_NAME
\getenv core_user          CORE_DB_USER
\getenv core_password      CORE_DB_PASSWORD
\getenv airflow_db         AIRFLOW_DB_NAME
\getenv airflow_user       AIRFLOW_DB_USER
\getenv airflow_password   AIRFLOW_DB_PASSWORD

-- ---------------------------------------------------------------------------------------------
-- 1. Access roles (LOGIN, no administration privileges). The password is synchronised with the
--    environment on every run, so it can be rotated by changing only the .env.
-- ---------------------------------------------------------------------------------------------
SELECT format('CREATE ROLE %I LOGIN', r)
FROM unnest(ARRAY[:'analytics_user', :'serving_user', :'core_user', :'airflow_user']) AS r
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r)
\gexec

ALTER ROLE :"analytics_user" WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD :'analytics_password';
ALTER ROLE :"serving_user"   WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD :'serving_password' CONNECTION LIMIT :serving_conn_limit;
ALTER ROLE :"core_user"      WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD :'core_password';
ALTER ROLE :"airflow_user"   WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD :'airflow_password';

-- The Data Serving role session is read-only, with a maximum time per statement.
ALTER ROLE :"serving_user" SET default_transaction_read_only = on;
ALTER ROLE :"serving_user" SET statement_timeout = :'serving_timeout';
ALTER ROLE :"serving_user" SET idle_in_transaction_session_timeout = '60s';

-- ---------------------------------------------------------------------------------------------
-- 2. Databases. Created only if missing; an existing database is kept as it is.
-- ---------------------------------------------------------------------------------------------
SELECT format('CREATE DATABASE %I OWNER %I', db, owner)
FROM (VALUES (:'analytics_db', :'analytics_user'),
             (:'core_db',      :'core_user'),
             (:'airflow_db',   :'airflow_user')) AS t(db, owner)
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = db)
\gexec

-- No database accepts PUBLIC connections: each role only enters its own.
REVOKE ALL ON DATABASE :"analytics_db" FROM PUBLIC;
REVOKE ALL ON DATABASE :"core_db"      FROM PUBLIC;
REVOKE ALL ON DATABASE :"airflow_db"   FROM PUBLIC;
GRANT CONNECT ON DATABASE :"analytics_db" TO :"serving_user";

-- ---------------------------------------------------------------------------------------------
-- 3. avanta_analytics: domain schemas (empty) and read-only privileges.
--    No existing table is moved, renamed or transformed.
--      business  processed business data and current indicators
--      metadata  document references, publication versions, data dictionary
--      pipeline  checkpoints and essential operational state (not visible to Data Serving)
-- ---------------------------------------------------------------------------------------------
\connect :"analytics_db"
\set ON_ERROR_STOP on

CREATE SCHEMA IF NOT EXISTS business AUTHORIZATION :"analytics_user";
CREATE SCHEMA IF NOT EXISTS metadata AUTHORIZATION :"analytics_user";
CREATE SCHEMA IF NOT EXISTS pipeline AUTHORIZATION :"analytics_user";

COMMENT ON SCHEMA business IS 'Processed business data and current indicators. Read by: Data Serving.';
COMMENT ON SCHEMA metadata IS 'Document references and publication versions. Read by: Data Serving.';
COMMENT ON SCHEMA pipeline IS 'Pipeline checkpoints and operational state. Processing only.';

REVOKE CREATE ON SCHEMA public FROM PUBLIC;
REVOKE ALL ON SCHEMA pipeline FROM PUBLIC;

GRANT USAGE ON SCHEMA business, metadata TO :"serving_user";
GRANT SELECT ON ALL TABLES IN SCHEMA business, metadata TO :"serving_user";
-- Tables the processing role creates in the future will also be readable.
ALTER DEFAULT PRIVILEGES FOR ROLE :"analytics_user" IN SCHEMA business, metadata
    GRANT SELECT ON TABLES TO :"serving_user";

-- ---------------------------------------------------------------------------------------------
-- 4. avanta_core: only the empty database. Its structure and migrations belong to the backend team.
-- ---------------------------------------------------------------------------------------------
\connect :"core_db"
\set ON_ERROR_STOP on
REVOKE CREATE ON SCHEMA public FROM PUBLIC;

-- ---------------------------------------------------------------------------------------------
-- 5. airflow_metadata: Airflow creates its schema with `airflow db migrate` (airflow-init service).
-- ---------------------------------------------------------------------------------------------
\connect :"airflow_db"
\set ON_ERROR_STOP on
REVOKE CREATE ON SCHEMA public FROM PUBLIC;

\echo 'postgres-init: roles, databases and privileges synchronised'
