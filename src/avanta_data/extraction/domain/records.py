"""Value objects returned by the sources."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

Record = dict[str, Any]
"""A raw record keyed by the source's original field names."""


@dataclass(frozen=True, slots=True)
class SourcePage:
    """One page of rows read from a source.

    Attributes:
        rows: Rows as returned by the source (fields with no value may be omitted).
        last_modified: Last modification of the dataset reported by the source, if any.
    """

    rows: list[Record]
    last_modified: datetime | None


@dataclass(frozen=True, slots=True)
class ColumnMetadata:
    """A dataset column as described by the source."""

    field_name: str
    data_type: str


@dataclass(frozen=True, slots=True)
class SourceMetadata:
    """Descriptive metadata of a dataset.

    Attributes:
        dataset_id: Identifier of the dataset at the source.
        name: Title published by the source.
        rows_updated_at: Last time the rows of the dataset changed.
        columns: Public columns.
    """

    dataset_id: str
    name: str
    rows_updated_at: datetime | None
    columns: tuple[ColumnMetadata, ...]

    @property
    def field_names(self) -> frozenset[str]:
        """Names of the public columns."""
        return frozenset(column.field_name for column in self.columns)
