"""Ports (interfaces) the use cases need from the outside world."""

from __future__ import annotations

from typing import Protocol

from avanta_data.extraction.domain.query import SourceQuery
from avanta_data.extraction.domain.records import SourceMetadata, SourcePage


class RecordSource(Protocol):
    """A provider able to read rows and metadata of its datasets.

    Implementations translate :class:`SourceQuery` into their own protocol and raise the domain's
    ``SourceError`` subclasses on failure.
    """

    async def fetch_rows(self, dataset_id: str, query: SourceQuery) -> SourcePage:
        """Read one page of rows matching ``query``."""
        ...

    async def fetch_metadata(self, dataset_id: str) -> SourceMetadata:
        """Read the descriptive metadata of a dataset."""
        ...
