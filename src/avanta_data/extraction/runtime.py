"""Composition root: wires configuration, infrastructure adapters and use cases.

This is the only module that knows every layer. Interfaces (the FastAPI API, future Airflow tasks
or Celery workers) obtain a ready :class:`DatasetExtractor` from here.

Example::

    from avanta_data.extraction.catalog import get_source
    from avanta_data.extraction.runtime import extraction_session

    async with extraction_session() as extractor:
        spec = get_source("secop_contracts")
        async for record in extractor.iter_records(spec, {"contract_type": ["Obra"]}):
            ...
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx

from avanta_data import __version__
from avanta_data.extraction.application.extractor import DatasetExtractor, PagingLimits
from avanta_data.extraction.config import ExtractionConfig, SocrataSettings, get_extraction_settings
from avanta_data.extraction.infrastructure.http import (
    ResilientHttpClient,
    RetryPolicy,
    build_async_client,
)
from avanta_data.extraction.infrastructure.socrata import SocrataRecordSource


@asynccontextmanager
async def extraction_session(
    config: ExtractionConfig | None = None,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> AsyncIterator[DatasetExtractor]:
    """Open the shared HTTP connection pool and yield a ready :class:`DatasetExtractor`.

    The pool is closed when the context exits. Open one session per process (or per task) and
    reuse it for every extraction so connections are kept alive.

    Args:
        config: Extraction configuration; defaults to the environment-based configuration.
        transport: Optional HTTP transport, used by tests to replace the network.

    Yields:
        The extractor bound to the open connection pool.
    """
    config = config or get_extraction_settings()
    socrata = config.socrata
    client = build_async_client(
        base_url=str(socrata.base_url).rstrip("/"),
        connect_timeout_s=socrata.connect_timeout_s,
        read_timeout_s=socrata.read_timeout_s,
        max_connections=socrata.max_connections,
        headers=_socrata_headers(socrata),
        transport=transport,
    )
    try:
        http = ResilientHttpClient(
            client,
            max_concurrency=socrata.max_concurrency,
            retry_policy=RetryPolicy(
                max_attempts=socrata.max_attempts,
                backoff_base_s=socrata.backoff_base_s,
                backoff_max_s=socrata.backoff_max_s,
            ),
        )
        limits = PagingLimits(**config.extraction.model_dump())
        yield DatasetExtractor(SocrataRecordSource(http), limits)
    finally:
        await client.aclose()


def _socrata_headers(socrata: SocrataSettings) -> dict[str, str]:
    headers = {
        "Accept": "application/json",
        "User-Agent": f"{socrata.user_agent}/{__version__}",
    }
    if socrata.app_token is not None:
        headers["X-App-Token"] = socrata.app_token.get_secret_value()
    return headers
