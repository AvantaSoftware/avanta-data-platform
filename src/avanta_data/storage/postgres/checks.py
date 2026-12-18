"""Identity and isolation checks on a PostgreSQL connection.

Kept apart from Settings: Settings validates the format of the configuration; these functions
check, against the real server, that the configuration points where it should and with the
expected privileges.

Origin: `avanta_data.persistence.checks` from version 0.1.0, generalised for the processing and
the read-only roles.
"""

from sqlalchemy import Engine, text

from avanta_data.config.settings import DatabaseSettings

_IDENTITY_SQL = text(
    """
    select current_database(),
           current_user,
           (select rolsuper from pg_roles where rolname = current_user),
           array(
               select datname from pg_database
               where not datistemplate
                 and datname not in (current_database(), 'postgres')
                 and has_database_privilege(datname, 'CONNECT')
               order by datname
           )
    """
)

# Write privileges on any table or schema of the current database.
_WRITE_PRIVILEGES_SQL = text(
    """
    select
      current_setting('default_transaction_read_only') = 'on',
      exists (
        select 1 from pg_class c join pg_namespace n on n.oid = c.relnamespace
        where c.relkind in ('r', 'p')
          and n.nspname not in ('pg_catalog', 'information_schema')
          and (has_table_privilege(c.oid, 'INSERT') or has_table_privilege(c.oid, 'UPDATE')
               or has_table_privilege(c.oid, 'DELETE') or has_table_privilege(c.oid, 'TRUNCATE'))
      ),
      exists (
        select 1 from pg_namespace n
        where n.nspname not like 'pg\\_%' and n.nspname <> 'information_schema'
          and has_schema_privilege(n.oid, 'CREATE')
      )
    """
)


class DatabaseCheckError(RuntimeError):
    """The connection works, but it does not point to the expected database or role."""


def verify_database_identity(engine: Engine, expected: DatabaseSettings, *, read_only: bool) -> None:
    """Check the database and role, that the role is not a superuser and cannot connect to other
    databases and, if `read_only`, that it cannot write or create objects.

    Raises DatabaseCheckError when a check fails; connection errors propagate unchanged.
    """
    with engine.connect() as conn:
        database, user, is_superuser, other_dbs = conn.execute(_IDENTITY_SQL).one()
        if read_only:
            session_read_only, can_write, can_create = conn.execute(_WRITE_PRIVILEGES_SQL).one()

    if database != expected.name:
        raise DatabaseCheckError(f"connected to {database!r}, expected {expected.name!r}")
    if user != expected.user:
        raise DatabaseCheckError(f"connected as {user!r}, expected {expected.user!r}")
    if is_superuser:
        raise DatabaseCheckError(f"role {user!r} is a superuser")
    if other_dbs:
        raise DatabaseCheckError(f"role {user!r} can connect to other databases: {other_dbs}")
    if read_only:
        if not session_read_only:
            raise DatabaseCheckError(f"role {user!r} lacks default_transaction_read_only")
        if can_write:
            raise DatabaseCheckError(f"role {user!r} has write privileges")
        if can_create:
            raise DatabaseCheckError(f"role {user!r} can create objects in some schema")
