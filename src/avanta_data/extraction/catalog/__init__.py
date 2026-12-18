"""Source catalog: the specs of every authorised dataset and lookup helpers.

The catalog is configuration data expressed with domain entities; it depends only on the domain.
"""

from __future__ import annotations

from types import MappingProxyType

from avanta_data.extraction.catalog.sources import CATALOG, EXCLUDED_DATASETS
from avanta_data.extraction.domain.errors import UnknownSourceError
from avanta_data.extraction.domain.specs import DatasetSpec, Module

SOURCES: MappingProxyType[str, DatasetSpec] = MappingProxyType(
    {spec.source_id: spec for spec in CATALOG}
)


def get_source(source_id: str) -> DatasetSpec:
    """Return the spec of a source.

    Args:
        source_id: Catalog identifier, for example ``secop_contracts``.

    Returns:
        The dataset specification.

    Raises:
        UnknownSourceError: No source has that identifier.
    """
    try:
        return SOURCES[source_id]
    except KeyError:
        raise UnknownSourceError(f"Unknown source: {source_id}", source_id=source_id) from None


def list_sources(module: Module | None = None) -> list[DatasetSpec]:
    """Return the catalog, optionally restricted to the sources used by one module.

    Args:
        module: Functional line to filter by; ``None`` returns every source.

    Returns:
        Specs in catalog order.
    """
    return [spec for spec in CATALOG if module is None or module in spec.modules]


__all__ = ["CATALOG", "EXCLUDED_DATASETS", "SOURCES", "get_source", "list_sources"]
