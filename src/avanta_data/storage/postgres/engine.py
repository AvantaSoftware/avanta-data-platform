"""Creación de engines de SQLAlchemy Core para las bases de la plataforma.

Solo SQLAlchemy Core: sin ORM ni modelos declarativos (ADR-0004). El esquema definitivo de
avanta_analytics está pendiente de aprobación.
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
            # Visible en pg_stat_activity: permite saber qué servicio abrió cada conexión.
            "application_name": application_name,
        },
    )
