-- =============================================================================================
-- Avanta · Inicialización idempotente de PostgreSQL (una instancia, tres bases lógicas)
--
-- Se ejecuta en cada `docker compose up` desde el servicio postgres-init, como superusuario.
-- Solo CREA lo que falta y ajusta privilegios: nunca borra bases, esquemas, tablas ni datos.
-- Las contraseñas se leen del entorno con \getenv (no aparecen en la línea de comandos).
--
--   Base               Propietario          Uso
--   avanta_analytics   avanta_analytics     Plataforma de datos (rol de procesamiento)
--   avanta_core        avanta_core          Backend principal: vacía, sin tablas ni migraciones
--   airflow_metadata   airflow              Metadatos de Airflow y result backend de Celery
--
--   Rol                Acceso
--   postgres           Administrador (superusuario); solo para inicialización y operación
--   avanta_analytics   Procesamiento: propietario de avanta_analytics y sus esquemas
--   avanta_serving_ro  Data Serving: SELECT en business y metadata; sesión de solo lectura
--   airflow            Propietario de airflow_metadata
--   avanta_core        Reservado al backend: propietario de avanta_core
--
-- La base heredada avanta_product (y su rol) no se modifica: queda pendiente de decisión.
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
-- 1. Roles de acceso (LOGIN, sin privilegios de administración). La contraseña se sincroniza
--    con el entorno en cada ejecución, lo que permite rotarla cambiando solo el .env.
-- ---------------------------------------------------------------------------------------------
SELECT format('CREATE ROLE %I LOGIN', r)
FROM unnest(ARRAY[:'analytics_user', :'serving_user', :'core_user', :'airflow_user']) AS r
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r)
\gexec

ALTER ROLE :"analytics_user" WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD :'analytics_password';
ALTER ROLE :"serving_user"   WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD :'serving_password' CONNECTION LIMIT :serving_conn_limit;
ALTER ROLE :"core_user"      WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD :'core_password';
ALTER ROLE :"airflow_user"   WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD :'airflow_password';

-- La sesión del rol de Data Serving es de solo lectura y con tiempo máximo por consulta.
ALTER ROLE :"serving_user" SET default_transaction_read_only = on;
ALTER ROLE :"serving_user" SET statement_timeout = :'serving_timeout';
ALTER ROLE :"serving_user" SET idle_in_transaction_session_timeout = '60s';

-- ---------------------------------------------------------------------------------------------
-- 2. Bases de datos. Se crean solo si no existen; una base existente se conserva tal cual.
-- ---------------------------------------------------------------------------------------------
SELECT format('CREATE DATABASE %I OWNER %I', db, owner)
FROM (VALUES (:'analytics_db', :'analytics_user'),
             (:'core_db',      :'core_user'),
             (:'airflow_db',   :'airflow_user')) AS t(db, owner)
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = db)
\gexec

-- Ninguna base acepta conexiones de PUBLIC: cada rol solo entra a la suya.
REVOKE ALL ON DATABASE :"analytics_db" FROM PUBLIC;
REVOKE ALL ON DATABASE :"core_db"      FROM PUBLIC;
REVOKE ALL ON DATABASE :"airflow_db"   FROM PUBLIC;
GRANT CONNECT ON DATABASE :"analytics_db" TO :"serving_user";

-- ---------------------------------------------------------------------------------------------
-- 3. avanta_analytics: esquemas de dominio (vacíos) y privilegios de solo lectura.
--    No se mueve, renombra ni transforma ninguna tabla existente.
--      business  datos de negocio procesados e indicadores vigentes
--      metadata  referencias documentales, versiones de publicación, diccionario de datos
--      pipeline  checkpoints y estado operacional indispensable (no visible para Data Serving)
-- ---------------------------------------------------------------------------------------------
\connect :"analytics_db"
\set ON_ERROR_STOP on

CREATE SCHEMA IF NOT EXISTS business AUTHORIZATION :"analytics_user";
CREATE SCHEMA IF NOT EXISTS metadata AUTHORIZATION :"analytics_user";
CREATE SCHEMA IF NOT EXISTS pipeline AUTHORIZATION :"analytics_user";

COMMENT ON SCHEMA business IS 'Datos de negocio procesados e indicadores vigentes. Lectura: Data Serving.';
COMMENT ON SCHEMA metadata IS 'Referencias documentales y versiones de publicación. Lectura: Data Serving.';
COMMENT ON SCHEMA pipeline IS 'Checkpoints y estado operacional del pipeline. Solo procesamiento.';

REVOKE CREATE ON SCHEMA public FROM PUBLIC;
REVOKE ALL ON SCHEMA pipeline FROM PUBLIC;

GRANT USAGE ON SCHEMA business, metadata TO :"serving_user";
GRANT SELECT ON ALL TABLES IN SCHEMA business, metadata TO :"serving_user";
-- Las tablas que el rol de procesamiento cree en el futuro también serán legibles.
ALTER DEFAULT PRIVILEGES FOR ROLE :"analytics_user" IN SCHEMA business, metadata
    GRANT SELECT ON TABLES TO :"serving_user";

-- ---------------------------------------------------------------------------------------------
-- 4. avanta_core: solo la base vacía. Su estructura y migraciones son del equipo de backend.
-- ---------------------------------------------------------------------------------------------
\connect :"core_db"
\set ON_ERROR_STOP on
REVOKE CREATE ON SCHEMA public FROM PUBLIC;

-- ---------------------------------------------------------------------------------------------
-- 5. airflow_metadata: Airflow crea su esquema con `airflow db migrate` (servicio airflow-init).
-- ---------------------------------------------------------------------------------------------
\connect :"airflow_db"
\set ON_ERROR_STOP on
REVOKE CREATE ON SCHEMA public FROM PUBLIC;

\echo 'postgres-init: roles, bases y privilegios sincronizados'
