"""Socrata (SODA 2.1) implementation of the :class:`RecordSource` port.

Endpoints used:
    GET /resource/{dataset_id}.json   rows, filtered and paged with SoQL parameters
    GET /api/views/{dataset_id}.json  dataset metadata (name, columns, last update)

The adapter renders domain queries as SoQL, validates the structure of every answer and translates
provider failures into the domain's exceptions. It knows nothing about the catalog or privacy
rules: that is the job of the use cases.
"""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any

import httpx

from avanta_data.extraction.domain.errors import (
    InvalidSourceResponseError,
    SchemaDriftError,
    SourceAccessDeniedError,
    SourceError,
    SourceNotFoundError,
    SourceQueryError,
)
from avanta_data.extraction.domain.query import SourceQuery
from avanta_data.extraction.domain.records import ColumnMetadata, SourceMetadata, SourcePage
from avanta_data.extraction.infrastructure.http import ResilientHttpClient
from avanta_data.extraction.infrastructure.socrata.soql import to_params

_DATASET_ID = re.compile(r"^[a-z0-9]{4}-[a-z0-9]{4}$")


class SocrataRecordSource:
    """Reads rows and metadata from a Socrata domain (implements ``RecordSource``)."""

    def __init__(self, http: ResilientHttpClient) -> None:
        """Create the adapter.

        Args:
            http: Shared HTTP client configured with the Socrata base URL, the application token
                header and the retry policy.
        """
        self._http = http

    async def fetch_rows(self, dataset_id: str, query: SourceQuery) -> SourcePage:
        """Fetch one page of rows.

        Args:
            dataset_id: Four-by-four dataset identifier.
            query: Domain query, including the page window.

        Returns:
            The validated page.

        Raises:
            SourceError: The provider failed, rejected the query or answered an invalid body.
        """
        response = await self._http.get(
            f"/resource/{_checked(dataset_id)}.json", params=to_params(query)
        )
        _raise_for_status(response, dataset_id)
        body = _json_body(response, dataset_id)
        if not isinstance(body, list) or not all(
            isinstance(row, dict) and all(isinstance(key, str) for key in row) for row in body
        ):
            raise InvalidSourceResponseError(
                f"Dataset {dataset_id} did not return a JSON array of objects"
            )
        return SourcePage(
            rows=body,
            last_modified=_http_date(response.headers.get("X-SODA2-Truth-Last-Modified")),
        )

    async def fetch_metadata(self, dataset_id: str) -> SourceMetadata:
        """Fetch the metadata of a dataset.

        Args:
            dataset_id: Four-by-four dataset identifier.

        Returns:
            The dataset metadata.

        Raises:
            SourceError: The provider failed or answered an invalid body.
        """
        response = await self._http.get(f"/api/views/{_checked(dataset_id)}.json")
        _raise_for_status(response, dataset_id)
        body = _json_body(response, dataset_id)
        try:
            columns = tuple(
                ColumnMetadata(field_name=c["fieldName"], data_type=c.get("dataTypeName", ""))
                for c in body["columns"]
                if not c["fieldName"].startswith(":")
            )
            updated = body.get("rowsUpdatedAt")
            return SourceMetadata(
                dataset_id=dataset_id,
                name=str(body.get("name", "")),
                rows_updated_at=datetime.fromtimestamp(updated, UTC) if updated else None,
                columns=columns,
            )
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            raise InvalidSourceResponseError(
                f"Dataset {dataset_id} returned malformed metadata"
            ) from exc


def _checked(dataset_id: str) -> str:
    if not _DATASET_ID.fullmatch(dataset_id):
        raise ValueError(f"Invalid Socrata dataset identifier: {dataset_id!r}")
    return dataset_id


def _json_body(response: httpx.Response, dataset_id: str) -> Any:
    try:
        return response.json()
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise InvalidSourceResponseError(f"Dataset {dataset_id} returned invalid JSON") from exc


def _raise_for_status(response: httpx.Response, dataset_id: str) -> None:
    status = response.status_code
    if status < 400:
        return
    code, message = _error_details(response)
    detail = f"Dataset {dataset_id}: HTTP {status}" + (f" ({message})" if message else "")
    if status in {401, 403}:
        raise SourceAccessDeniedError(detail)
    if status == 404:
        raise SourceNotFoundError(detail)
    if status == 400 and "no-such-column" in code:
        raise SchemaDriftError(detail)
    if status == 400:
        raise SourceQueryError(detail)
    raise SourceError(detail)


def _error_details(response: httpx.Response) -> tuple[str, str]:
    """Extract the error code and message of a Socrata error body, if any."""
    try:
        body = response.json()
    except (json.JSONDecodeError, UnicodeDecodeError):
        return "", ""
    if not isinstance(body, dict):
        return "", ""
    code = str(body.get("errorCode") or body.get("code") or "")
    message = str(body.get("message") or "")[:300]
    if not code and "no such column" in message.lower():
        code = "query.soql.no-such-column"
    return code, message


def _http_date(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return parsedate_to_datetime(value).astimezone(UTC)
    except (TypeError, ValueError):
        return None
