"""Socrata adapter (infrastructure): requests, response validation and error translation."""

from __future__ import annotations

from datetime import UTC, datetime

import httpx
import pytest
from extraction_fakes import Recorder, error_response, make_source, metadata_response, rows_response

from avanta_data.extraction.domain.errors import (
    InvalidSourceResponseError,
    SchemaDriftError,
    SourceAccessDeniedError,
    SourceNotFoundError,
    SourceQueryError,
)
from avanta_data.extraction.domain.query import Condition, Operator, SourceQuery

pytestmark = pytest.mark.anyio


def client_for(handler):
    return make_source(handler, max_attempts=1)


async def test_fetch_rows_renders_the_domain_query_and_parses_headers():
    recorder = Recorder(lambda r: rows_response([{"a": "1"}]))
    client, raw = client_for(recorder)
    query = SourceQuery(
        fields=("a",), conditions=(Condition("a", Operator.EQ, ("1",)),), order_by=(":id",)
    ).page(limit=5)
    async with raw:
        page = await client.fetch_rows("jbjy-vk9h", query)
    assert recorder.requests[0].url.path == "/resource/jbjy-vk9h.json"
    assert recorder.params() == {
        "$select": "a", "$where": "(a = '1')", "$order": ":id", "$limit": "5"
    }
    assert page.rows == [{"a": "1"}]
    assert page.last_modified == datetime(2026, 12, 17, 5, 44, 6, tzinfo=UTC)


async def test_fetch_metadata_excludes_system_columns():
    client, raw = client_for(Recorder(lambda r: metadata_response(["a", "b"], name="X")))
    async with raw:
        metadata = await client.fetch_metadata("jbjy-vk9h")
    assert metadata.name == "X"
    assert metadata.field_names == {"a", "b"}
    assert metadata.rows_updated_at is not None


@pytest.mark.parametrize(
    ("response", "error"),
    [
        (error_response(400, "query.soql.no-such-column", "No such column: x"), SchemaDriftError),
        (error_response(400, "", "No such column: x"), SchemaDriftError),
        (error_response(400, "query.soql.type-mismatch", "bad"), SourceQueryError),
        (error_response(403, "authentication_required"), SourceAccessDeniedError),
        (error_response(401), SourceAccessDeniedError),
        (error_response(404, "not_found"), SourceNotFoundError),
        (httpx.Response(200, content=b"<html>"), InvalidSourceResponseError),
        (httpx.Response(200, json={"rows": []}), InvalidSourceResponseError),
        (httpx.Response(200, json=[1, 2]), InvalidSourceResponseError),
    ],
)
async def test_provider_failures_are_translated(response, error):
    client, raw = client_for(Recorder(lambda r: response))
    async with raw:
        with pytest.raises(error):
            await client.fetch_rows("jbjy-vk9h", SourceQuery(fields=("a",)).page(limit=1))


async def test_malformed_metadata_is_rejected():
    client, raw = client_for(Recorder(lambda r: httpx.Response(200, json={"name": "x"})))
    async with raw:
        with pytest.raises(InvalidSourceResponseError):
            await client.fetch_metadata("jbjy-vk9h")


async def test_dataset_identifiers_are_validated_before_any_request():
    recorder = Recorder(lambda r: rows_response([]))
    client, raw = client_for(recorder)
    async with raw:
        with pytest.raises(ValueError):
            await client.fetch_rows("../x", SourceQuery(fields=("a",)))
    assert not recorder.requests
