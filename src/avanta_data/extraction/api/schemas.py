"""HTTP contracts (request enums and response models) of the extraction API.

Response models read use-case results and domain entities directly (``from_attributes``), so no
field is copied by hand. Only the models that add or reshape data have a factory method.
"""

from __future__ import annotations

import dataclasses
from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from avanta_data.extraction.application.results import ExtractionPage
from avanta_data.extraction.catalog import CATALOG
from avanta_data.extraction.domain.query import Operator
from avanta_data.extraction.domain.records import SourceMetadata
from avanta_data.extraction.domain.specs import DatasetSpec, FieldKind, Module

# Built from the catalog so OpenAPI lists every valid source identifier.
SourceId = StrEnum("SourceId", {spec.source_id: spec.source_id for spec in CATALOG})  # type: ignore[misc]
SourceId.__doc__ = "Catalog identifier of a source."


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, from_attributes=True)


class Problem(_Model):
    """Error body following RFC 9457 (``application/problem+json``)."""

    type: str = Field(default="about:blank", description="Problem type URI.")
    title: str = Field(description="Short summary of the error type.")
    status: int = Field(description="HTTP status code.")
    detail: str = Field(description="Explanation of this occurrence.")
    source_id: str | None = Field(default=None, description="Source involved, when known.")


class HealthResponse(_Model):
    """Liveness of the extraction API process."""

    status: str = Field(examples=["ok"])


class FilterInfo(_Model):
    """A filter accepted by a source, applied at the source."""

    name: str = Field(description="Public filter name, used as 'name:value'.")
    field: str = Field(description="Original field name at the source.")
    operator: Operator
    kind: FieldKind
    description: str


class ExcludedSourceInfo(_Model):
    """A dataset reviewed and deliberately left out of the catalog."""

    dataset_id: str
    title: str
    reason: str
    replacement: str | None


class SourceSummary(_Model):
    """Catalog entry of a source."""

    source_id: str = Field(examples=["secop_contracts"])
    dataset_id: str = Field(examples=["jbjy-vk9h"])
    title: str
    provider: str
    modules: list[Module]
    description: str
    dataset_url: str = Field(description="Public page of the dataset at the source.")

    @classmethod
    def from_spec(cls, spec: DatasetSpec, base_url: str, **extra: Any) -> SourceSummary:
        """Build the model of ``spec``; ``extra`` fills the fields of subclasses."""
        return cls.model_validate(
            {
                **_attributes(spec),
                "provider": spec.provider.value,
                "modules": sorted(spec.modules),
                "dataset_url": f"{base_url}/d/{spec.dataset_id}",
                **extra,
            }
        )


class SourceListResponse(_Model):
    """The source catalog."""

    count: int
    sources: list[SourceSummary]
    excluded: list[ExcludedSourceInfo] = Field(
        description="Datasets reviewed and excluded, with the verified reason."
    )


class LiveMetadata(_Model):
    """Metadata read from the source at request time."""

    name: str
    rows_updated_at: datetime | None
    column_count: int

    @classmethod
    def from_metadata(cls, metadata: SourceMetadata) -> LiveMetadata:
        """Build the model of ``metadata``."""
        return cls(name=metadata.name, rows_updated_at=metadata.rows_updated_at,
                   column_count=len(metadata.columns))


class SourceDetail(SourceSummary):
    """Full description of a source: fields, filters, privacy rules and live metadata."""

    fields: list[str] = Field(description="Allowlisted fields returned in every record.")
    filters: list[FilterInfo]
    redacted_fields: list[str] = Field(
        description="Fields blanked (null) when they do not identify a legal entity."
    )
    legal_entities_only: bool = Field(description="Rows of natural persons are excluded.")
    required_filters: list[str] = Field(
        description="Filters of which at least one is mandatory (empty: none required)."
    )
    notes: list[str] = Field(description="Verified limitations of the source.")
    live_metadata: LiveMetadata | None = Field(
        default=None, description="Source metadata; null if not requested or unavailable."
    )
    live_metadata_error: str | None = None

    @classmethod
    def describe(
        cls,
        spec: DatasetSpec,
        base_url: str,
        *,
        live: SourceMetadata | None = None,
        live_error: str | None = None,
    ) -> SourceDetail:
        """Build the detail of ``spec`` with optional live metadata or its error."""
        return cls.from_spec(  # type: ignore[return-value]
            spec,
            base_url,
            filters=[FilterInfo.model_validate(f) for f in spec.filters],
            redacted_fields=sorted(spec.redacted_fields),
            legal_entities_only=bool(spec.row_filters),
            live_metadata=LiveMetadata.from_metadata(live) if live else None,
            live_metadata_error=live_error,
        )


class SchemaCheckResponse(_Model):
    """Comparison between the catalog fields and the source's current columns."""

    source_id: str
    dataset_id: str
    compatible: bool = Field(description="Every catalog field still exists at the source.")
    missing_fields: list[str]
    unselected_fields: list[str] = Field(
        description="Source columns deliberately excluded from the allowlist."
    )
    rows_updated_at: datetime | None


class PageInfo(_Model):
    """Pagination state of a records page."""

    limit: int = Field(description="Rows requested from the source.")
    fetched: int = Field(description="Rows returned by the source before privacy filters.")
    returned: int = Field(description="Records in this response.")
    next_cursor: str | None = Field(description="Pass as 'cursor' to get the next page.")
    consistency_warning: bool = Field(
        description="The dataset changed since the first page; rows may be skipped or repeated."
    )


class RecordsPage(_Model):
    """One page of raw records, keeping the source's original field names."""

    source_id: str
    dataset_id: str
    retrieved_at: datetime
    source_last_modified: datetime | None
    fields: list[str]
    records: list[dict[str, Any]]
    page: PageInfo

    @classmethod
    def from_page(cls, page: ExtractionPage) -> RecordsPage:
        """Build the response of ``page``, grouping its pagination state."""
        info = PageInfo.model_validate({**_attributes(page), "returned": len(page.records)})
        return cls.model_validate({**_attributes(page), "page": info})


class AvailabilityItem(_Model):
    """Result of probing one source."""

    source_id: str
    dataset_id: str
    available: bool
    latency_ms: int
    source_last_modified: datetime | None
    error: str | None
    detail: str | None


class AvailabilityReport(_Model):
    """Availability of several sources, probed concurrently."""

    checked_at: datetime
    available: int
    unavailable: int
    results: list[AvailabilityItem]


def _attributes(obj: Any) -> dict[str, Any]:
    """Field values of a dataclass instance (shallow, unlike ``dataclasses.asdict``)."""
    return {field.name: getattr(obj, field.name) for field in dataclasses.fields(obj)}
