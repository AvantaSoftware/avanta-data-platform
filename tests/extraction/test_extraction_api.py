"""Extraction API: HTTP contracts, problem responses, NDJSON export and OpenAPI documentation."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator

import httpx
import pytest
from extraction_fakes import Handler, error_response, metadata_response, paged_source, rows_response
from fastapi.testclient import TestClient

from avanta_data.extraction.api.app import create_app
from avanta_data.extraction.catalog import CATALOG, get_source
from avanta_data.extraction.config import ExtractionConfig, SocrataSettings

ADDITIONS = get_source("secop_contract_additions")


def numbered(total: int) -> Handler:
    """A paged additions dataset whose metadata publishes every catalog field."""
    return paged_source(total, columns=ADDITIONS.fields, name="SECOP II - Adiciones")


@pytest.fixture
def config() -> ExtractionConfig:
    """Configuration without retries or real delays."""
    config = ExtractionConfig()
    config.__dict__["socrata"] = SocrataSettings(
        base_url="https://soda.test", max_attempts=1, app_token="secret-token"
    )
    return config


@pytest.fixture
def make_client(config) -> Iterator[Callable[[Handler], TestClient]]:
    clients: list[TestClient] = []

    def factory(handler: Handler) -> TestClient:
        client = TestClient(create_app(config, transport=httpx.MockTransport(handler)))
        client.__enter__()
        clients.append(client)
        return client

    yield factory
    for client in clients:
        client.__exit__(None, None, None)


def test_health(make_client):
    response = make_client(numbered(0)).get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_catalog_lists_sources_and_exclusions(make_client):
    client = make_client(numbered(0))
    body = client.get("/v1/sources").json()
    assert body["count"] == len(CATALOG)
    assert {item["dataset_id"] for item in body["excluded"]} == {"6sji-yk9b", "e2u2-swiw"}
    profile = client.get("/v1/sources", params={"module": "contractor_profile"}).json()
    assert profile["count"] == 5
    assert client.get("/v1/sources", params={"module": "bogus"}).status_code == 422


def test_describe_source_includes_filters_privacy_and_live_metadata(make_client):
    body = make_client(numbered(0)).get("/v1/sources/secop_contracts").json()
    assert body["dataset_id"] == "jbjy-vk9h"
    assert body["dataset_url"] == "https://soda.test/d/jbjy-vk9h"
    assert "contract_type" in {f["name"] for f in body["filters"]}
    assert set(body["redacted_fields"]) == {"documento_proveedor", "proveedor_adjudicado"}
    assert body["live_metadata"]["name"] == "SECOP II - Adiciones"


def test_describe_source_reports_live_metadata_failures(make_client):
    client = make_client(lambda request: error_response(403))
    body = client.get("/v1/sources/secop_contracts").json()
    assert body["live_metadata"] is None
    assert body["live_metadata_error"].startswith("Source access denied")


def test_unknown_sources_are_rejected(make_client):
    assert make_client(numbered(0)).get("/v1/sources/nope/records").status_code == 422


def test_records_page_and_cursor(make_client):
    client = make_client(numbered(3))
    first = client.get(f"/v1/sources/{ADDITIONS.source_id}/records", params={"limit": 2}).json()
    assert first["fields"] == list(ADDITIONS.fields)
    assert [r["identificador"] for r in first["records"]] == ["0", "1"]
    assert first["page"]["returned"] == 2
    second = client.get(
        f"/v1/sources/{ADDITIONS.source_id}/records",
        params={"limit": 2, "cursor": first["page"]["next_cursor"]},
    ).json()
    assert [r["identificador"] for r in second["records"]] == ["2"]
    assert second["page"]["next_cursor"] is None


def test_records_filters_are_sent_to_the_source(make_client):
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return rows_response([])

    make_client(handler).get(
        f"/v1/sources/{ADDITIONS.source_id}/records",
        params=[("filter", "addition_type:Valor"), ("filter", "registered_from:2026-01-01")],
    )
    where = seen[0].url.params["$where"]
    assert "tipo = 'Valor'" in where
    assert "fecharegistro >= '2026-01-01T00:00:00'" in where
    assert seen[0].headers["X-App-Token"] == "secret-token"


def test_invalid_filters_return_problem_details(make_client):
    response = make_client(numbered(0)).get(
        f"/v1/sources/{ADDITIONS.source_id}/records", params={"filter": "bogus:1"}
    )
    assert response.status_code == 422
    assert response.headers["content-type"] == "application/problem+json"
    body = response.json()
    assert body["title"] == "Invalid extraction request"
    assert body["source_id"] == ADDITIONS.source_id


@pytest.mark.parametrize(
    ("response", "status", "retry_after"),
    [
        (httpx.Response(503), 503, None),
        (httpx.Response(429, headers={"Retry-After": "9"}), 503, "9"),
        (error_response(403), 502, None),
        (error_response(400, "query.soql.no-such-column"), 502, None),
    ],
)
def test_provider_failures_return_problem_details(make_client, response, status, retry_after):
    reply = make_client(lambda request: response).get(f"/v1/sources/{ADDITIONS.source_id}/records")
    assert reply.status_code == status
    assert reply.headers["content-type"] == "application/problem+json"
    assert reply.headers.get("Retry-After") == retry_after


def test_provider_timeouts_return_504(make_client):
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    reply = make_client(handler).get(f"/v1/sources/{ADDITIONS.source_id}/records")
    assert reply.status_code == 504


def test_export_streams_ndjson(make_client):
    response = make_client(numbered(5)).get(
        f"/v1/sources/{ADDITIONS.source_id}/records/export",
        params={"page_size": 2, "max_records": 4},
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/x-ndjson")
    assert response.headers["X-Dataset-Id"] == ADDITIONS.dataset_id
    lines = [json.loads(line) for line in response.text.splitlines()]
    assert [line["identificador"] for line in lines] == ["0", "1", "2", "3"]


def test_export_of_an_empty_result_is_an_empty_body(make_client):
    response = make_client(numbered(0)).get(f"/v1/sources/{ADDITIONS.source_id}/records/export")
    assert response.status_code == 200
    assert response.text == ""


def test_export_reports_first_page_failures_as_problems(make_client):
    response = make_client(lambda request: error_response(403)).get(
        f"/v1/sources/{ADDITIONS.source_id}/records/export"
    )
    assert response.status_code == 502
    assert response.headers["content-type"] == "application/problem+json"


def test_export_ends_with_an_error_line_when_a_later_page_fails(make_client):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.params.get("$offset"):
            return httpx.Response(503)
        return rows_response([{"identificador": "0"}, {"identificador": "1"}])

    response = make_client(handler).get(
        f"/v1/sources/{ADDITIONS.source_id}/records/export", params={"page_size": 2}
    )
    lines = [json.loads(line) for line in response.text.splitlines()]
    assert [line.get("identificador") for line in lines[:2]] == ["0", "1"]
    assert lines[-1]["_error"]["title"] == "Source unavailable"


def test_schema_check_endpoint(make_client):
    body = make_client(numbered(0)).get(f"/v1/sources/{ADDITIONS.source_id}/schema-check").json()
    assert body["compatible"] is True
    assert body["missing_fields"] == []


def test_availability_endpoint_probes_a_module(make_client):
    body = make_client(lambda request: rows_response([{}])).get(
        "/v1/sources/availability", params={"module": "contractor_profile"}
    ).json()
    assert body["available"] == 5
    assert body["unavailable"] == 0


def test_openapi_documents_every_endpoint_and_source(make_client):
    schema = make_client(numbered(0)).get("/openapi.json").json()
    assert set(schema["paths"]) == {
        "/health",
        "/v1/sources",
        "/v1/sources/availability",
        "/v1/sources/{source_id}",
        "/v1/sources/{source_id}/schema-check",
        "/v1/sources/{source_id}/records",
        "/v1/sources/{source_id}/records/export",
    }
    assert set(schema["components"]["schemas"]["SourceId"]["enum"]) == {
        spec.source_id for spec in CATALOG
    }
    records = schema["paths"]["/v1/sources/{source_id}/records"]["get"]
    assert {"422", "502", "503", "504"} <= set(records["responses"])
    for path in schema["paths"].values():
        for operation in path.values():
            assert operation.get("summary") and operation.get("description")
