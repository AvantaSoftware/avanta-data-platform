"""Application factory of the extraction API.

The API is a thin interface over the use cases: it validates HTTP parameters, delegates to
:class:`~avanta_data.extraction.application.extractor.DatasetExtractor` and serialises the
result. It has no database or object-storage access and is independent of the Data Serving API.

Endpoints:
    GET /health                                   liveness
    GET /v1/sources                               source catalog (and excluded datasets)
    GET /v1/sources/availability                  concurrent one-row probe of the sources
    GET /v1/sources/{source_id}                   fields, filters, privacy rules, live metadata
    GET /v1/sources/{source_id}/schema-check      catalog fields vs provider columns
    GET /v1/sources/{source_id}/records           one page of records (cursor pagination)
    GET /v1/sources/{source_id}/records/export    every matching record as NDJSON
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from fastapi.middleware.gzip import GZipMiddleware

from avanta_data import __version__
from avanta_data.extraction.api.errors import install_error_handlers
from avanta_data.extraction.api.routers import health, sources
from avanta_data.extraction.config import ExtractionConfig, get_extraction_settings
from avanta_data.extraction.runtime import extraction_session

DESCRIPTION = """
Extraction layer of the Avanta data platform (pipeline stage 1).

Reads raw records from the authorised external sources (SODA 2.1 datasets on datos.gov.co) and
returns them without persisting or transforming them. Field names keep the provider's original
spelling.

* **Filters** are applied at the provider. Each source declares its own (`GET /v1/sources/{id}`).
* **Privacy**: only allowlisted fields are requested. Names and identification numbers of
  natural persons are returned as `null`; contractor-profile sources contain legal entities only.
* **Errors** use `application/problem+json` (RFC 9457).
"""

OPENAPI_TAGS = [
    {"name": "sources", "description": "Catalog, diagnostics and record extraction."},
    {"name": "operations", "description": "Process health."},
]


def create_app(
    config: ExtractionConfig | None = None,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> FastAPI:
    """Create the extraction API.

    Args:
        config: Extraction configuration; defaults to the environment-based configuration.
        transport: Optional HTTP transport for the providers, used by tests.

    Returns:
        The FastAPI application. Its lifespan opens and closes the shared HTTP pool.
    """
    config = config or get_extraction_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with extraction_session(config, transport=transport) as extractor:
            app.state.extractor = extractor
            yield

    app = FastAPI(
        title="Avanta Data Extraction API",
        version=__version__,
        description=DESCRIPTION,
        openapi_tags=OPENAPI_TAGS,
        lifespan=lifespan,
        redoc_url=None,
    )
    app.state.config = config
    app.add_middleware(GZipMiddleware, minimum_size=1024)
    install_error_handlers(app)
    app.include_router(health.router)
    app.include_router(sources.router)
    return app
