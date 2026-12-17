"""Data Serving API: solo la base técnica, sin endpoints de negocio.

Expone únicamente comprobaciones operativas:
    GET /health        el proceso está vivo (no toca la base)
    GET /health/ready  la conexión de solo lectura a avanta_analytics funciona y está aislada

Los contratos REST (OpenAPI versionado), la autenticación entre servicios, los DTOs y las
consultas por dominio se definirán cuando se conozcan los requerimientos de los consumidores.

Origen: `avanta_data.api.main` de la versión 0.1.0 (health check), adaptado al rol de solo
lectura y a una fábrica de aplicación.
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
        # La documentación interactiva solo se publica en desarrollo.
        docs_url="/docs" if is_dev else None,
        redoc_url=None,
        openapi_url="/openapi.json" if is_dev else None,
    )

    @app.get("/health", tags=["operación"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/health/ready", tags=["operación"])
    def ready() -> dict[str, str]:
        try:
            verify_database_identity(engine, settings.serving_db, read_only=True)
        except DatabaseCheckError as exc:
            logger.error("serving_db_misconfigured", reason=str(exc))
            raise HTTPException(status_code=503, detail="avanta_analytics mal configurada") from exc
        except SQLAlchemyError as exc:
            logger.warning("serving_db_unavailable", error=type(exc).__name__)
            raise HTTPException(status_code=503, detail="avanta_analytics no disponible") from exc
        return {"status": "ok", "avanta_analytics": "read-only"}

    return app
