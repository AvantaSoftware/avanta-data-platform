"""Verificaciones de identidad y aislamiento sobre una conexión PostgreSQL.

Separadas de Settings: Settings valida el formato de la configuración; estas funciones
comprueban, contra el servidor real, que esa configuración apunta a donde debe y con los
privilegios esperados.

Origen: `avanta_data.persistence.checks` de la versión 0.1.0, generalizado para el rol de
procesamiento y el de solo lectura.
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

# Privilegios de escritura sobre cualquier tabla o esquema de la base actual.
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
    """La conexión funciona, pero no apunta a la base o al rol esperados."""


def verify_database_identity(engine: Engine, expected: DatabaseSettings, *, read_only: bool) -> None:
    """Comprueba base, rol, que el rol no es superusuario ni puede conectarse a bases ajenas
    y, si `read_only`, que no puede escribir ni crear objetos.

    Lanza DatabaseCheckError si no se cumple; los errores de conexión se propagan tal cual.
    """
    with engine.connect() as conn:
        database, user, is_superuser, other_dbs = conn.execute(_IDENTITY_SQL).one()
        if read_only:
            session_read_only, can_write, can_create = conn.execute(_WRITE_PRIVILEGES_SQL).one()

    if database != expected.name:
        raise DatabaseCheckError(f"conectado a {database!r}, se esperaba {expected.name!r}")
    if user != expected.user:
        raise DatabaseCheckError(f"conectado como {user!r}, se esperaba {expected.user!r}")
    if is_superuser:
        raise DatabaseCheckError(f"el rol {user!r} es superusuario")
    if other_dbs:
        raise DatabaseCheckError(f"el rol {user!r} puede conectarse a otras bases: {other_dbs}")
    if read_only:
        if not session_read_only:
            raise DatabaseCheckError(f"el rol {user!r} no tiene default_transaction_read_only")
        if can_write:
            raise DatabaseCheckError(f"el rol {user!r} tiene privilegios de escritura")
        if can_create:
            raise DatabaseCheckError(f"el rol {user!r} puede crear objetos en algún esquema")
