"""Alembic environment for avanta_analytics.

- Connects with the processing role (ANALYTICS_DB_*), owner of the database.
- The version table lives in the `pipeline` schema, out of Data Serving's reach.
- No declarative metadata (SQLAlchemy Core): migrations are written explicitly.
- Affects only avanta_analytics; avanta_core is the backend's responsibility.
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
