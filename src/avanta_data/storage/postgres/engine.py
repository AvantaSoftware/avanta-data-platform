"""Creation of SQLAlchemy Core engines for the platform databases.

SQLAlchemy Core only: no ORM or declarative models (ADR-0004). The final avanta_analytics schema
is pending approval.
"""

from sqlalchemy import Engine, create_engine

from avanta_data.config.settings import DatabaseSettings


def create_db_engine(db: DatabaseSettings, *, application_name: str) -> Engine:
    return create_engine(
        db.url,
        pool_pre_ping=True,
        pool_size=db.pool_size,
        connect_args={
            "connect_timeout": db.connect_timeout_s,
            # Visible in pg_stat_activity: shows which service opened each connection.
            "application_name": application_name,
        },
    )
