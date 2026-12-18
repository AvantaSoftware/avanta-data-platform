"""Test doubles for the extraction layer: a programmable Socrata API on ``httpx.MockTransport``."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import httpx

from avanta_data.extraction.application.extractor import DatasetExtractor, PagingLimits
from avanta_data.extraction.domain.query import SourceQuery
from avanta_data.extraction.domain.records import (
    ColumnMetadata,
    Record,
    SourceMetadata,
    SourcePage,
)
from avanta_data.extraction.infrastructure.http import (
    ResilientHttpClient,
    RetryPolicy,
    build_async_client,
)
from avanta_data.extraction.infrastructure.socrata import SocrataRecordSource

BASE_URL = "https://soda.test"
LAST_MODIFIED = "Thu, 17 Dec 2026 05:44:06 GMT"

Handler = Callable[[httpx.Request], httpx.Response]


def rows_response(
    rows: list[dict[str, Any]],
    *,
    last_modified: str | None = LAST_MODIFIED,
    status_code: int = 200,
) -> httpx.Response:
    """A ``/resource`` answer with SODA headers."""
    headers = {"X-SODA2-Truth-Last-Modified": last_modified} if last_modified else {}
    return httpx.Response(status_code, json=rows, headers=headers)


def metadata_response(columns: Sequence[str], *, name: str = "Dataset",
                      updated: int = 1_797_000_000) -> httpx.Response:
    """An ``/api/views`` answer."""
    body = {
        "name": name,
        "rowsUpdatedAt": updated,
        "columns": [{"fieldName": ":id", "dataTypeName": "meta_data"}]
        + [{"fieldName": c, "dataTypeName": "text"} for c in columns],
    }
    return httpx.Response(200, json=body)


def error_response(status_code: int, code: str = "", message: str = "") -> httpx.Response:
    """A Socrata error answer."""
    return httpx.Response(status_code, json={"errorCode": code, "message": message, "error": True})


@dataclass
class Recorder:
    """Wraps a handler and records every request it receives."""

    handler: Handler
    requests: list[httpx.Request] = field(default_factory=list)

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.handler(request)

    def params(self, index: int = -1) -> dict[str, str]:
        """Query parameters of a recorded request."""
        return dict(self.requests[index].url.params)

    def offsets(self) -> list[int]:
        """``$offset`` of every recorded request."""
        return [int(r.url.params.get("$offset", "0")) for r in self.requests]


def paged_source(total: int, *, columns: Sequence[str] = (), name: str = "Dataset") -> Recorder:
    """A dataset of ``total`` numbered rows that honours ``$limit``/``$offset``.

    Rows look like ``{"identificador": "<n>", "id_contrato": "C<n>"}``; metadata requests
    describe ``columns``.
    """

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.startswith("/api/views/"):
            return metadata_response(columns, name=name)
        limit = int(request.url.params["$limit"])
        offset = int(request.url.params.get("$offset", "0"))
        return rows_response(
            [{"identificador": str(i), "id_contrato": f"C{i}"}
             for i in range(offset, min(offset + limit, total))]
        )

    return Recorder(handler)


@dataclass
class SleepRecorder:
    """Replacement for ``asyncio.sleep`` that records the requested delays."""

    delays: list[float] = field(default_factory=list)

    async def __call__(self, delay: float) -> None:
        self.delays.append(delay)


def make_http(
    handler: Callable[[httpx.Request], Any],
    *,
    max_attempts: int = 3,
    max_concurrency: int = 4,
    sleep: SleepRecorder | None = None,
) -> tuple[ResilientHttpClient, httpx.AsyncClient]:
    """A resilient client over a mock transport (the caller closes the raw client)."""
    client = build_async_client(
        base_url=BASE_URL,
        connect_timeout_s=1,
        read_timeout_s=1,
        max_connections=10,
        transport=httpx.MockTransport(handler),
    )
    http = ResilientHttpClient(
        client,
        max_concurrency=max_concurrency,
        retry_policy=RetryPolicy(max_attempts=max_attempts, backoff_base_s=0.01, backoff_max_s=1),
        sleep=sleep or SleepRecorder(),
    )
    return http, client


def make_source(handler: Handler, **http_options: Any
                ) -> tuple[SocrataRecordSource, httpx.AsyncClient]:
    """A Socrata adapter over a mock transport (the caller closes the raw client)."""
    http, client = make_http(handler, **http_options)
    return SocrataRecordSource(http), client


def make_extractor(handler: Handler, limits: PagingLimits | None = None, **http_options: Any
                   ) -> tuple[DatasetExtractor, httpx.AsyncClient]:
    """An extractor over a mock transport (the caller closes the raw client)."""
    source, client = make_source(handler, **http_options)
    return DatasetExtractor(source, limits), client


@dataclass
class InMemorySource:
    """In-memory implementation of the ``RecordSource`` port (no HTTP involved).

    It serves ``rows`` honouring the page window, reports ``last_modified`` (one value per call
    when a list is given), describes ``columns`` and raises ``errors[dataset_id]`` when set.
    """

    rows: list[Record] = field(default_factory=list)
    columns: Sequence[str] = ()
    last_modified: datetime | list[datetime | None] | None = datetime(2026, 12, 17, tzinfo=UTC)
    errors: dict[str, Exception] = field(default_factory=dict)
    queries: list[SourceQuery] = field(default_factory=list)

    async def fetch_rows(self, dataset_id: str, query: SourceQuery) -> SourcePage:
        self.queries.append(query)
        if dataset_id in self.errors:
            raise self.errors[dataset_id]
        end = None if query.limit is None else query.offset + query.limit
        stamp = self.last_modified
        if isinstance(stamp, list):
            stamp = stamp.pop(0)
        return SourcePage(rows=self.rows[query.offset:end], last_modified=stamp)

    async def fetch_metadata(self, dataset_id: str) -> SourceMetadata:
        if dataset_id in self.errors:
            raise self.errors[dataset_id]
        return SourceMetadata(
            dataset_id=dataset_id,
            name="Dataset",
            rows_updated_at=None,
            columns=tuple(ColumnMetadata(name, "text") for name in self.columns),
        )
