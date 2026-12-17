"""PostgreSQL: bases, roles, aislamiento entre bases y Data Serving de solo lectura."""

from __future__ import annotations

import psycopg
import pytest

pytestmark = pytest.mark.infra


def _connect(pg_conninfo, env, db_key: str, user_key: str, password_key: str) -> psycopg.Connection:
    return psycopg.connect(**pg_conninfo(env[db_key], env[user_key], env[password_key]), autocommit=True)


@pytest.fixture(scope="module")
def superuser(pg_conninfo, env):
    with psycopg.connect(
        **pg_conninfo("postgres", env["POSTGRES_SUPERUSER"], env["POSTGRES_SUPERUSER_PASSWORD"]),
        autocommit=True,
    ) as conn:
        yield conn


def test_server_version_is_17(superuser):
    version = superuser.execute("SHOW server_version").fetchone()[0]
    assert version.startswith("17."), version


def test_expected_databases_exist(superuser, env):
    names = {r[0] for r in superuser.execute("SELECT datname FROM pg_database WHERE NOT datistemplate")}
    assert {env["ANALYTICS_DB_NAME"], env["CORE_DB_NAME"], env["AIRFLOW_DB_NAME"]} <= names


def test_application_roles_are_not_privileged(superuser, env):
    roles = [env[k] for k in ("ANALYTICS_DB_USER", "SERVING_DB_USER", "CORE_DB_USER", "AIRFLOW_DB_USER")]
    rows = superuser.execute(
        "SELECT rolname, rolsuper, rolcreaterole, rolcreatedb, rolreplication, rolbypassrls "
        "FROM pg_roles WHERE rolname = ANY(%s)",
        (roles,),
    ).fetchall()
    assert {r[0] for r in rows} == set(roles)
    for name, *flags in rows:
        assert not any(flags), f"{name} tiene privilegios elevados: {flags}"


def test_core_database_is_empty(pg_conninfo, env):
    with _connect(pg_conninfo, env, "CORE_DB_NAME", "CORE_DB_USER", "CORE_DB_PASSWORD") as conn:
        count = conn.execute(
            "SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE n.nspname NOT IN ('pg_catalog', 'information_schema') AND n.nspname NOT LIKE 'pg_toast%%' "
            "AND c.relkind IN ('r', 'p', 'v', 'm', 'S', 'f')"
        ).fetchone()[0]
    assert count == 0, "avanta_core debe estar vacía en la fase cero (sin tablas ni migraciones)"


def test_analytics_schemas_prepared(pg_conninfo, env):
    with _connect(pg_conninfo, env, "ANALYTICS_DB_NAME", "ANALYTICS_DB_USER", "ANALYTICS_DB_PASSWORD") as conn:
        rows = dict(
            conn.execute(
                "SELECT nspname, pg_get_userbyid(nspowner) FROM pg_namespace "
                "WHERE nspname IN ('business', 'metadata', 'pipeline')"
            ).fetchall()
        )
    assert rows == {s: env["ANALYTICS_DB_USER"] for s in ("business", "metadata", "pipeline")}


def test_airflow_metadata_is_migrated(pg_conninfo, env):
    with _connect(pg_conninfo, env, "AIRFLOW_DB_NAME", "AIRFLOW_DB_USER", "AIRFLOW_DB_PASSWORD") as conn:
        version = conn.execute("SELECT version_num FROM alembic_version").fetchone()[0]
        runs = conn.execute("SELECT count(*) FROM dag_run").fetchone()[0]
    assert version
    assert runs >= 0


@pytest.mark.parametrize(
    ("user_key", "password_key", "forbidden_db_key"),
    [
        ("ANALYTICS_DB_USER", "ANALYTICS_DB_PASSWORD", "CORE_DB_NAME"),
        ("ANALYTICS_DB_USER", "ANALYTICS_DB_PASSWORD", "AIRFLOW_DB_NAME"),
        ("SERVING_DB_USER", "SERVING_DB_PASSWORD", "CORE_DB_NAME"),
        ("SERVING_DB_USER", "SERVING_DB_PASSWORD", "AIRFLOW_DB_NAME"),
        ("AIRFLOW_DB_USER", "AIRFLOW_DB_PASSWORD", "ANALYTICS_DB_NAME"),
        ("AIRFLOW_DB_USER", "AIRFLOW_DB_PASSWORD", "CORE_DB_NAME"),
        ("CORE_DB_USER", "CORE_DB_PASSWORD", "ANALYTICS_DB_NAME"),
    ],
)
def test_cross_database_access_is_denied(pg_conninfo, env, user_key, password_key, forbidden_db_key):
    with pytest.raises(psycopg.OperationalError) as exc:
        psycopg.connect(**pg_conninfo(env[forbidden_db_key], env[user_key], env[password_key])).close()
    assert "permission denied" in str(exc.value)


def test_wrong_password_is_rejected(pg_conninfo, env):
    with pytest.raises(psycopg.OperationalError) as exc:
        psycopg.connect(**pg_conninfo(env["ANALYTICS_DB_NAME"], env["ANALYTICS_DB_USER"], "wrong-password")).close()
    assert "password authentication failed" in str(exc.value)


@pytest.fixture
def serving(pg_conninfo, env):
    with _connect(pg_conninfo, env, "ANALYTICS_DB_NAME", "SERVING_DB_USER", "SERVING_DB_PASSWORD") as conn:
        yield conn


def test_serving_session_is_read_only(serving, env):
    assert serving.execute("SHOW default_transaction_read_only").fetchone()[0] == "on"
    assert serving.execute("SHOW statement_timeout").fetchone()[0] == env["SERVING_DB_STATEMENT_TIMEOUT"]
    assert serving.execute("SELECT has_schema_privilege('business', 'USAGE')").fetchone()[0]


@pytest.mark.parametrize(
    "statement",
    [
        "CREATE TABLE business.should_not_exist (id int)",
        "CREATE TABLE public.should_not_exist (id int)",
        "CREATE SCHEMA should_not_exist",
    ],
)
def test_serving_cannot_write(serving, statement):
    with pytest.raises((psycopg.errors.ReadOnlySqlTransaction, psycopg.errors.InsufficientPrivilege)):
        serving.execute(statement)


def test_serving_cannot_escape_read_only_mode(serving):
    """Aunque desactive el modo de solo lectura de su sesión, no tiene privilegios de escritura."""
    serving.execute("SET default_transaction_read_only = off")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        serving.execute("CREATE TABLE business.should_not_exist (id int)")
