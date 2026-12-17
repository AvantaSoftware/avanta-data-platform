"""Entorno de Alembic para avanta_analytics.

- Conecta con el rol de procesamiento (ANALYTICS_DB_*), propietario de la base.
- La tabla de versiones vive en el esquema `pipeline`, fuera del alcance de Data Serving.
- Sin metadatos declarativos (SQLAlchemy Core): las migraciones se escriben explícitamente.
- Solo afecta a avanta_analytics; avanta_core es responsabilidad del backend.
"""

from alembic import context
from sqlalchemy import create_engine, pool

from avanta_data.config.settings import AnalyticsDatabaseSettings

VERSION_SCHEMA = "pipeline"


def run_migrations_offline() -> None:
    context.configure(
        url=AnalyticsDatabaseSettings().url.render_as_string(hide_password=True),
        literal_binds=True,
        version_table_schema=VERSION_SCHEMA,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(AnalyticsDatabaseSettings().url, poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            version_table_schema=VERSION_SCHEMA,
            transaction_per_migration=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
