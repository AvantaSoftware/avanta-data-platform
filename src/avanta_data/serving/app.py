"""Data Serving API: technical foundation only, no business endpoints.

It exposes only operational checks:
    GET /health        the process is alive (does not touch the database)
    GET /health/ready  the read-only connection to avanta_analytics works and is isolated

REST contracts (versioned OpenAPI), service-to-service authentication, DTOs and domain queries
will be defined once the consumers' requirements are known.

Origin: `avanta_data.api.main` from version 0.1.0 (health check), adapted to the read-only role
and to an application factory.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, HTTPException
from sqlalchemy.exc import SQLAlchemyError

from avanta_data import __version__
from avanta_data.config.settings import Settings
from avanta_data.storage.postgres.checks import DatabaseCheckError, verify_database_identity
from avanta_data.storage.postgres.engine import create_db_engine

logger = structlog.get_logger(__name__)


def create_app(settings: Settings) -> FastAPI:
    engine = create_db_engine(settings.serving_db, application_name="avanta-data-serving")
    is_dev = settings.app.env == "development"

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        engine.dispose()

    app = FastAPI(
        title="Avanta Data Serving API",
        version=__version__,
        lifespan=lifespan,
        # Interactive documentation is published only in development.
        docs_url="/docs" if is_dev else None,
        redoc_url=None,
        openapi_url="/openapi.json" if is_dev else None,
    )

    @app.get("/health", tags=["operations"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/health/ready", tags=["operations"])
    def ready() -> dict[str, str]:
        try:
            verify_database_identity(engine, settings.serving_db, read_only=True)
        except DatabaseCheckError as exc:
            logger.error("serving_db_misconfigured", reason=str(exc))
            raise HTTPException(status_code=503, detail="avanta_analytics misconfigured") from exc
        except SQLAlchemyError as exc:
            logger.warning("serving_db_unavailable", error=type(exc).__name__)
            raise HTTPException(status_code=503, detail="avanta_analytics unavailable") from exc
        return {"status": "ok", "avanta_analytics": "read-only"}

    return app
