"""Contract tests against the real providers (datos.gov.co).

Skipped by default; run them with::

    EXTRACTION_LIVE_TESTS=1 uv run --locked --all-extras pytest tests/extraction -m live

For every catalogued source they check that the dataset is reachable, that every allowlisted
field still exists, and that a one-row extraction succeeds with the privacy rules applied.
"""

from __future__ import annotations

import os

import pytest

from avanta_data.extraction.catalog import CATALOG
from avanta_data.extraction.domain.privacy import is_legal_entity_nit
from avanta_data.extraction.domain.specs import DatasetSpec
from avanta_data.extraction.runtime import extraction_session

pytestmark = [
    pytest.mark.live,
    pytest.mark.anyio,
    pytest.mark.skipif(
        os.environ.get("EXTRACTION_LIVE_TESTS") != "1",
        reason="live test: set EXTRACTION_LIVE_TESTS=1 to query datos.gov.co",
    ),
]

# Cheap filter for the sources that refuse unfiltered extractions.
REQUIRED_FILTERS = {
    "ideam_precipitation": {"observed_from": ["2026-12-01"]},
}


@pytest.mark.parametrize("spec", CATALOG, ids=[spec.source_id for spec in CATALOG])
async def test_source_schema_and_extraction(spec: DatasetSpec):
    async with extraction_session() as extractor:
        check = await extractor.check_schema(spec)
        assert check.compatible, f"{spec.source_id} lost fields: {check.missing_fields}"
        page = await extractor.extract_page(spec, REQUIRED_FILTERS.get(spec.source_id), limit=5)
    assert page.fetched >= 1
    for record in page.records:
        assert set(record) == set(spec.fields)
        for rule in spec.row_filters:
            assert is_legal_entity_nit(record[rule.identifier_field])
        for rule in spec.redactions:
            if record[rule.identifier_field] is not None:
                assert is_legal_entity_nit(record[rule.identifier_field])
