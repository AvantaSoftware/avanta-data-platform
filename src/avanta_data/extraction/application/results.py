"""Outputs of the extraction use cases."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from avanta_data.extraction.domain.records import Record


@dataclass(frozen=True, slots=True)
class ExtractionPage:
    """One page of extracted records.

    Attributes:
        source_id: Catalog identifier of the source.
        dataset_id: Identifier of the dataset at the source.
        fields: Fields present in every record, in catalog order.
        records: Records after shaping and privacy rules.
        limit: Page size requested from the source.
        fetched: Rows returned by the source before record-level privacy filters.
        next_cursor: Token of the next page, or ``None`` on the last page.
        source_last_modified: Last modification of the dataset reported by the source.
        consistency_warning: The dataset changed since the first page of this pagination.
        retrieved_at: When the page was read.
    """

    source_id: str
    dataset_id: str
    fields: tuple[str, ...]
    records: list[Record]
    limit: int
    fetched: int
    next_cursor: str | None
    source_last_modified: datetime | None
    consistency_warning: bool
    retrieved_at: datetime


@dataclass(frozen=True, slots=True)
class SchemaCheck:
    """Comparison between the catalog fields and the source's current columns.

    Attributes:
        source_id: Catalog identifier of the source.
        dataset_id: Identifier of the dataset at the source.
        compatible: Every catalog field still exists at the source.
        missing_fields: Catalog fields the source no longer publishes.
        unselected_fields: Source columns deliberately left out of the allowlist.
        rows_updated_at: Last time the source's rows changed.
    """

    source_id: str
    dataset_id: str
    compatible: bool
    missing_fields: tuple[str, ...]
    unselected_fields: tuple[str, ...]
    rows_updated_at: datetime | None


@dataclass(frozen=True, slots=True)
class AvailabilityResult:
    """Outcome of probing one source with a one-row request.

    Attributes:
        source_id: Catalog identifier of the source.
        dataset_id: Identifier of the dataset at the source.
        available: The probe returned a valid answer.
        latency_ms: Duration of the probe, retries included.
        source_last_modified: Last modification reported by the source, when available.
        error: Error title when the probe failed.
        detail: Error message when the probe failed.
    """

    source_id: str
    dataset_id: str
    available: bool
    latency_ms: int
    source_last_modified: datetime | None = None
    error: str | None = None
    detail: str | None = None
