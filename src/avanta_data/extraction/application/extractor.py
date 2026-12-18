"""Extraction use cases, shared by every dataset and every interface.

A single :class:`DatasetExtractor` serves the whole catalog: dataset-specific behaviour (fields,
filters, mandatory conditions, order, privacy rules) comes from its :class:`DatasetSpec`, and the
rows come from any :class:`~avanta_data.extraction.application.ports.RecordSource`. The extractor
does not know which provider, protocol or framework is involved, so the FastAPI API, Airflow tasks
and Celery workers all reuse it unchanged.

Every read follows the same steps:

1. validate the caller filters and turn them into domain conditions;
2. request only the allowlisted fields, with the spec's mandatory conditions and total order;
3. shape each row to exactly the allowlisted fields (sources may omit empty fields);
4. apply the record-level privacy policy.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator, Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import partial

import structlog

from avanta_data.extraction.application.filters import FilterValues, build_conditions
from avanta_data.extraction.application.pagination import PageCursor, filters_fingerprint
from avanta_data.extraction.application.ports import RecordSource
from avanta_data.extraction.application.results import (
    AvailabilityResult,
    ExtractionPage,
    SchemaCheck,
)
from avanta_data.extraction.domain.errors import ExtractionError, InvalidRequestError
from avanta_data.extraction.domain.privacy import protect
from avanta_data.extraction.domain.query import SourceQuery
from avanta_data.extraction.domain.records import Record, SourceMetadata, SourcePage
from avanta_data.extraction.domain.specs import DatasetSpec

logger = structlog.get_logger(__name__)

MAX_SOURCE_PAGE_SIZE = 50_000


@dataclass(frozen=True, slots=True)
class PagingLimits:
    """Page-size limits applied by the use cases.

    Attributes:
        default_page_size: Records per page when the caller does not specify a limit.
        max_page_size: Maximum records per page of :meth:`DatasetExtractor.extract_page`.
        export_page_size: Rows per source request while streaming.
        max_export_records: Maximum records returned by one stream.
    """

    default_page_size: int = 1_000
    max_page_size: int = 10_000
    export_page_size: int = 10_000
    max_export_records: int = 1_000_000


class DatasetExtractor:
    """Extracts records from any catalog dataset through a :class:`RecordSource`."""

    def __init__(self, source: RecordSource, limits: PagingLimits | None = None) -> None:
        """Create the extractor.

        Args:
            source: Port implementation that reads rows and metadata.
            limits: Page-size limits; defaults to :class:`PagingLimits`.
        """
        self._source = source
        self._limits = limits or PagingLimits()

    # --- Query construction --------------------------------------------------------------------

    def build_query(self, spec: DatasetSpec, filters: FilterValues | None = None) -> SourceQuery:
        """Build the query of ``spec`` without the page window.

        Args:
            spec: Dataset specification.
            filters: Caller filters grouped by public name.

        Returns:
            Query of the allowlisted fields with the mandatory and caller conditions, in the
            spec's total order.

        Raises:
            InvalidRequestError: The filters are invalid for this dataset.
        """
        return SourceQuery(
            fields=spec.fields,
            conditions=(*spec.base_conditions, *build_conditions(spec, filters)),
            order_by=spec.order_by,
        )

    # --- Extraction ----------------------------------------------------------------------------

    async def extract_page(
        self,
        spec: DatasetSpec,
        filters: FilterValues | None = None,
        *,
        limit: int | None = None,
        cursor: str | None = None,
    ) -> ExtractionPage:
        """Extract one page of records.

        Args:
            spec: Dataset specification.
            filters: Caller filters grouped by public name.
            limit: Page size; defaults to ``default_page_size`` (never above ``max_page_size``).
            cursor: Token returned by the previous page, if any.

        Returns:
            The page and the cursor of the next one.

        Raises:
            InvalidRequestError: Invalid filters, limit or cursor.
            SourceError: The source failed.
        """
        page_size = self._page_size(limit, self._limits.max_page_size)
        fingerprint = filters_fingerprint(spec.source_id, filters)
        position = (
            PageCursor.decode(cursor, expected_fingerprint=fingerprint)
            if cursor
            else PageCursor(offset=0, fingerprint=fingerprint)
        )
        query = self.build_query(spec, filters).page(limit=page_size, offset=position.offset)
        page = await self._fetch(spec, query)

        last_modified = _iso(page.last_modified)
        reference = position.last_modified if cursor else last_modified
        next_cursor = None
        if len(page.rows) == page_size:
            next_cursor = PageCursor(
                offset=position.offset + page_size,
                fingerprint=fingerprint,
                last_modified=reference,
            ).encode()
        return ExtractionPage(
            source_id=spec.source_id,
            dataset_id=spec.dataset_id,
            fields=spec.fields,
            records=list(_present(spec, page.rows)),
            limit=page_size,
            fetched=len(page.rows),
            next_cursor=next_cursor,
            source_last_modified=page.last_modified,
            consistency_warning=bool(cursor and reference and last_modified != reference),
            retrieved_at=datetime.now(UTC),
        )

    async def iter_records(
        self,
        spec: DatasetSpec,
        filters: FilterValues | None = None,
        *,
        page_size: int | None = None,
        max_records: int | None = None,
    ) -> AsyncIterator[Record]:
        """Stream every record matching the filters, page by page, with constant memory.

        The next page is requested while the current one is consumed (one page of read-ahead),
        so network latency overlaps with the consumer's work.

        Args:
            spec: Dataset specification.
            filters: Caller filters grouped by public name.
            page_size: Rows per source request; defaults to ``export_page_size``.
            max_records: Stop after this many records; defaults to ``max_export_records``.

        Yields:
            Records after shaping and privacy rules.

        Raises:
            InvalidRequestError: Invalid filters or limits (before any request is sent).
            SourceError: The source failed.
        """
        size = self._page_size(page_size or self._limits.export_page_size, MAX_SOURCE_PAGE_SIZE)
        cap = max_records or self._limits.max_export_records
        if cap < 1:
            raise InvalidRequestError("max_records must be >= 1")
        query = self.build_query(spec, filters)

        def request(offset: int) -> asyncio.Task[SourcePage]:
            return asyncio.create_task(self._fetch(spec, query.page(limit=size, offset=offset)))

        offset, emitted = 0, 0
        first_modified: datetime | None = None
        pending: asyncio.Task[SourcePage] | None = request(0)
        try:
            while pending is not None:
                page = await pending
                pending = None
                if offset == 0:
                    first_modified = page.last_modified
                elif page.last_modified != first_modified:
                    logger.warning("extraction_dataset_changed_mid_stream",
                                   source_id=spec.source_id)
                    first_modified = page.last_modified
                if len(page.rows) == size and emitted + len(page.rows) < cap:
                    pending = request(offset + size)
                for record in _present(spec, page.rows):
                    yield record
                    emitted += 1
                    if emitted >= cap:
                        return
                offset += size
        finally:
            if pending is not None:
                pending.cancel()
            logger.info("extraction_stream_finished", source_id=spec.source_id, records=emitted)

    # --- Diagnostics ---------------------------------------------------------------------------

    async def describe(self, spec: DatasetSpec) -> SourceMetadata:
        """Return the source's live metadata of the dataset."""
        return await self._source.fetch_metadata(spec.dataset_id)

    async def check_schema(self, spec: DatasetSpec) -> SchemaCheck:
        """Compare the catalog fields with the source's current columns.

        Args:
            spec: Dataset specification.

        Returns:
            Missing catalog fields and source columns outside the allowlist.
        """
        metadata = await self.describe(spec)
        published = metadata.field_names
        missing = tuple(name for name in spec.fields if name not in published)
        return SchemaCheck(
            source_id=spec.source_id,
            dataset_id=spec.dataset_id,
            compatible=not missing,
            missing_fields=missing,
            unselected_fields=tuple(sorted(published - set(spec.fields))),
            rows_updated_at=metadata.rows_updated_at,
        )

    async def check_availability(self, specs: Iterable[DatasetSpec]) -> list[AvailabilityResult]:
        """Probe several sources concurrently with a one-row request each.

        The probe requests every allowlisted field, so it also detects schema drift. Concurrency
        is bounded by the source adapter.

        Args:
            specs: Sources to probe.

        Returns:
            One result per source, in the given order. Failures are reported, not raised.
        """
        return list(await asyncio.gather(*(self._probe(spec) for spec in specs)))

    # --- Internals -----------------------------------------------------------------------------

    async def _probe(self, spec: DatasetSpec) -> AvailabilityResult:
        started = time.perf_counter()
        result = partial(AvailabilityResult, spec.source_id, spec.dataset_id)
        query = SourceQuery(fields=spec.fields, conditions=spec.base_conditions).page(limit=1)
        try:
            page = await self._fetch(spec, query)
        except ExtractionError as exc:
            return result(False, _elapsed_ms(started), error=exc.title, detail=exc.message)
        return result(True, _elapsed_ms(started), source_last_modified=page.last_modified)

    async def _fetch(self, spec: DatasetSpec, query: SourceQuery) -> SourcePage:
        started = time.perf_counter()
        try:
            page = await self._source.fetch_rows(spec.dataset_id, query)
        except ExtractionError as exc:
            exc.source_id = exc.source_id or spec.source_id
            logger.warning("extraction_page_failed", source_id=spec.source_id,
                           offset=query.offset, error=exc.title)
            raise
        # Only counts and timings are logged: record contents may contain personal data.
        logger.debug("extraction_page_fetched", source_id=spec.source_id, offset=query.offset,
                     rows=len(page.rows), duration_ms=_elapsed_ms(started))
        return page

    def _page_size(self, requested: int | None, maximum: int) -> int:
        if requested is None:
            return min(self._limits.default_page_size, maximum)
        if requested < 1 or requested > maximum:
            raise InvalidRequestError(f"Page size must be between 1 and {maximum}")
        return requested


def _present(spec: DatasetSpec, rows: Sequence[Record]) -> Iterable[Record]:
    """Shape rows to exactly the allowlisted fields and apply the privacy policy."""
    return protect(({name: row.get(name) for name in spec.fields} for row in rows), spec)


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _elapsed_ms(started: float) -> int:
    return int((time.perf_counter() - started) * 1000)
