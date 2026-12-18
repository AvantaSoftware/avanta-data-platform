"""Source endpoints: catalog, live metadata, schema checks, availability and record extraction."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Annotated, Any

import structlog
from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse

from avanta_data.extraction.api.dependencies import Config, Extractor, FilterQuery
from avanta_data.extraction.api.errors import problem_responses
from avanta_data.extraction.api.schemas import (
    AvailabilityItem,
    AvailabilityReport,
    ExcludedSourceInfo,
    RecordsPage,
    SchemaCheckResponse,
    SourceDetail,
    SourceId,
    SourceListResponse,
    SourceSummary,
)
from avanta_data.extraction.application.filters import parse_filter_expressions
from avanta_data.extraction.catalog import EXCLUDED_DATASETS, get_source, list_sources
from avanta_data.extraction.domain.errors import ExtractionError
from avanta_data.extraction.domain.records import SourceMetadata
from avanta_data.extraction.domain.specs import Module

logger = structlog.get_logger(__name__)

router = APIRouter(prefix="/v1/sources", tags=["sources"])

NDJSON_MEDIA_TYPE = "application/x-ndjson"

ModuleQuery = Annotated[
    Module | None, Query(description="Only sources used by this functional module.")
]


def _base_url(config: Config) -> str:
    return str(config.socrata.base_url).rstrip("/")


@router.get("", summary="List the source catalog")
async def list_catalog(config: Config, module: ModuleQuery = None) -> SourceListResponse:
    """Return every authorised source, optionally restricted to one module, plus the datasets
    that were reviewed and excluded (with the verified reason)."""
    specs = list_sources(module)
    return SourceListResponse(
        count=len(specs),
        sources=[SourceSummary.from_spec(spec, _base_url(config)) for spec in specs],
        excluded=[ExcludedSourceInfo.model_validate(item) for item in EXCLUDED_DATASETS],
    )


@router.get("/availability", summary="Probe the availability of the sources")
async def availability(extractor: Extractor, module: ModuleQuery = None) -> AvailabilityReport:
    """Request one row of every source (or of one module's sources) concurrently, with the
    allowlisted fields, so unreachable datasets and schema changes are detected. Failures are
    reported per source; the endpoint itself answers 200."""
    results = await extractor.check_availability(list_sources(module))
    available = sum(result.available for result in results)
    return AvailabilityReport(
        checked_at=datetime.now(UTC),
        available=available,
        unavailable=len(results) - available,
        results=[AvailabilityItem.model_validate(result) for result in results],
    )


@router.get("/{source_id}", summary="Describe a source")
async def describe_source(
    source_id: SourceId,
    extractor: Extractor,
    config: Config,
    include_live: Annotated[
        bool, Query(description="Also read the provider's live metadata.")
    ] = True,
) -> SourceDetail:
    """Return the fields, filters, privacy rules and verified limitations of a source and,
    optionally, the provider's live metadata. A provider failure while reading the live metadata
    is reported in ``live_metadata_error`` instead of failing the request."""
    spec = get_source(source_id.value)
    live: SourceMetadata | None = None
    live_error: str | None = None
    if include_live:
        try:
            live = await extractor.describe(spec)
        except ExtractionError as exc:
            live_error = f"{exc.title}: {exc.message}"
    return SourceDetail.describe(spec, _base_url(config), live=live, live_error=live_error)


@router.get(
    "/{source_id}/schema-check",
    summary="Compare the catalog fields with the provider's schema",
    responses=problem_responses(502, 503, 504),
)
async def schema_check(source_id: SourceId, extractor: Extractor) -> SchemaCheckResponse:
    """Report catalog fields that the provider no longer publishes and provider columns that
    are deliberately not selected."""
    check = await extractor.check_schema(get_source(source_id.value))
    return SchemaCheckResponse.model_validate(check)


@router.get(
    "/{source_id}/records",
    summary="Extract one page of records",
    responses=problem_responses(422, 502, 503, 504),
)
async def extract_records(
    source_id: SourceId,
    extractor: Extractor,
    filters: FilterQuery = [],  # noqa: B006 - FastAPI copies query defaults per request
    limit: Annotated[
        int | None,
        Query(ge=1, le=50_000, description="Records per page (default and maximum come from "
              "EXTRACTION_DEFAULT_PAGE_SIZE and EXTRACTION_MAX_PAGE_SIZE)."),
    ] = None,
    cursor: Annotated[
        str | None, Query(description="'next_cursor' returned by the previous page.")
    ] = None,
) -> RecordsPage:
    """Extract one page of raw records filtered at the source. Records keep the provider's
    original field names; identity fields of natural persons are returned as null."""
    page = await extractor.extract_page(
        get_source(source_id.value),
        parse_filter_expressions(filters),
        limit=limit,
        cursor=cursor,
    )
    return RecordsPage.from_page(page)


@router.get(
    "/{source_id}/records/export",
    summary="Stream every matching record as NDJSON",
    response_class=StreamingResponse,
    responses={
        200: {
            "description": "One JSON record per line. If the provider fails after the stream "
            "started, the last line is an object with a single '_error' key.",
            "content": {NDJSON_MEDIA_TYPE: {}},
        },
        **problem_responses(422, 502, 503, 504),
    },
)
async def export_records(
    source_id: SourceId,
    extractor: Extractor,
    filters: FilterQuery = [],  # noqa: B006 - FastAPI copies query defaults per request
    max_records: Annotated[
        int | None,
        Query(ge=1, description="Stop after this many records (default "
              "EXTRACTION_MAX_EXPORT_RECORDS)."),
    ] = None,
    page_size: Annotated[
        int | None,
        Query(ge=1, le=50_000, description="Rows per provider request (default "
              "EXTRACTION_EXPORT_PAGE_SIZE)."),
    ] = None,
) -> StreamingResponse:
    """Stream all records matching the filters with constant memory, reading the provider page
    by page with one page of read-ahead. The first page is read before the response starts, so
    invalid requests and provider failures on the first page return a problem response."""
    spec = get_source(source_id.value)
    records = extractor.iter_records(
        spec,
        parse_filter_expressions(filters),
        page_size=page_size,
        max_records=max_records,
    )
    try:
        first: dict[str, Any] | None = await anext(records)
    except StopAsyncIteration:
        first = None
    except BaseException:
        await records.aclose()
        raise

    async def body() -> AsyncIterator[bytes]:
        try:
            if first is None:
                return
            yield _ndjson(first)
            async for record in records:
                yield _ndjson(record)
        except ExtractionError as exc:
            logger.warning("extraction_export_interrupted", source_id=spec.source_id,
                           error=exc.title)
            yield _ndjson({"_error": {"title": exc.title, "detail": exc.message}})
        finally:
            await records.aclose()

    return StreamingResponse(
        body(),
        media_type=NDJSON_MEDIA_TYPE,
        headers={"X-Source-Id": spec.source_id, "X-Dataset-Id": spec.dataset_id},
    )


def _ndjson(record: dict[str, Any]) -> bytes:
    return (json.dumps(record, ensure_ascii=False, default=str) + "\n").encode()
