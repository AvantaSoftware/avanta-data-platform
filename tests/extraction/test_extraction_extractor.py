"""Extraction use cases (application), tested against an in-memory ``RecordSource``.

No HTTP is involved: the use cases depend only on the port.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from extraction_fakes import InMemorySource

from avanta_data.extraction.application.extractor import DatasetExtractor, PagingLimits
from avanta_data.extraction.catalog import get_source
from avanta_data.extraction.domain.errors import InvalidRequestError, SourceAccessDeniedError
from avanta_data.extraction.domain.query import Condition, Operator

pytestmark = pytest.mark.anyio

ADDITIONS = get_source("secop_contract_additions")
CONTRACTS = get_source("secop_contracts")


def numbered(total: int) -> list[dict[str, str]]:
    return [{"identificador": str(i), "id_contrato": f"C{i}"} for i in range(total)]


def extractor_for(source: InMemorySource, limits: PagingLimits | None = None) -> DatasetExtractor:
    return DatasetExtractor(source, limits)


def test_build_query_requests_the_allowlist_with_conditions_and_total_order():
    query = extractor_for(InMemorySource()).build_query(CONTRACTS, {"contract_type": ["Obra"]})
    assert query.fields == CONTRACTS.fields
    assert query.conditions == (Condition("tipo_de_contrato", Operator.EQ, ("Obra",)),)
    assert query.order_by == (":id",)


def test_build_query_applies_mandatory_conditions_and_the_spec_order():
    extractor = extractor_for(InMemorySource())
    rues = extractor.build_query(get_source("rues_registrations"))
    assert rues.conditions == get_source("rues_registrations").base_conditions
    precipitation = extractor.build_query(
        get_source("ideam_precipitation"), {"observed_from": ["2026-12-01"]}
    )
    assert precipitation.order_by == ("fechaobservacion", ":id")


async def test_page_records_are_shaped_and_protected():
    source = InMemorySource(rows=[
        {"id_contrato": "C1", "tipodocproveedor": "NIT", "documento_proveedor": "901788894",
         "proveedor_adjudicado": "ACME SAS", "unexpected": "dropped"},
        {"id_contrato": "C2", "tipodocproveedor": "Cédula de Ciudadanía",
         "documento_proveedor": "1061370119", "proveedor_adjudicado": "JUAN PÉREZ"},
    ])
    page = await extractor_for(source).extract_page(CONTRACTS, limit=10)
    first, second = page.records
    assert set(first) == set(CONTRACTS.fields)
    assert first["proveedor_adjudicado"] == "ACME SAS"
    assert first["valor_del_contrato"] is None
    assert second["documento_proveedor"] is None and second["proveedor_adjudicado"] is None
    assert (page.fetched, page.next_cursor) == (2, None)


async def test_cursor_pagination_walks_the_dataset_without_overlap():
    source = InMemorySource(rows=numbered(5))
    extractor = extractor_for(source)
    seen, cursor = [], None
    while True:
        page = await extractor.extract_page(ADDITIONS, limit=2, cursor=cursor)
        seen += [r["identificador"] for r in page.records]
        if (cursor := page.next_cursor) is None:
            break
    assert seen == ["0", "1", "2", "3", "4"]
    assert [q.offset for q in source.queries] == [0, 2, 4]


async def test_cursor_is_bound_to_its_filters():
    extractor = extractor_for(InMemorySource(rows=numbered(10)))
    page = await extractor.extract_page(ADDITIONS, {"addition_type": ["A"]}, limit=2)
    with pytest.raises(InvalidRequestError, match="different source or filter"):
        await extractor.extract_page(ADDITIONS, {"addition_type": ["B"]}, cursor=page.next_cursor)
    with pytest.raises(InvalidRequestError, match="Malformed"):
        await extractor.extract_page(ADDITIONS, cursor="not-a-cursor")


async def test_consistency_warning_when_dataset_changes_mid_pagination():
    stamps = [datetime(2026, 12, 17, tzinfo=UTC), datetime(2026, 12, 18, tzinfo=UTC)]
    extractor = extractor_for(InMemorySource(rows=numbered(4), last_modified=stamps))
    first = await extractor.extract_page(ADDITIONS, limit=2)
    second = await extractor.extract_page(ADDITIONS, limit=2, cursor=first.next_cursor)
    assert not first.consistency_warning
    assert second.consistency_warning


async def test_page_size_limits_are_enforced():
    extractor = extractor_for(InMemorySource(rows=numbered(1)), PagingLimits(max_page_size=100))
    with pytest.raises(InvalidRequestError):
        await extractor.extract_page(ADDITIONS, limit=101)
    # The default page size (1000) never exceeds the configured maximum.
    assert (await extractor.extract_page(ADDITIONS)).limit == 100


async def test_iter_records_streams_every_page():
    source = InMemorySource(rows=numbered(7))
    records = [r async for r in extractor_for(source).iter_records(ADDITIONS, page_size=3)]
    assert [r["identificador"] for r in records] == [str(i) for i in range(7)]
    assert [q.offset for q in source.queries] == [0, 3, 6]


async def test_iter_records_stops_at_max_records_without_extra_requests():
    source = InMemorySource(rows=numbered(100))
    extractor = extractor_for(source)
    records = [r async for r in extractor.iter_records(ADDITIONS, page_size=5, max_records=7)]
    assert len(records) == 7
    assert len(source.queries) == 2


async def test_iter_records_validates_filters_before_requesting():
    source = InMemorySource(rows=numbered(1))
    with pytest.raises(InvalidRequestError):
        async for _ in extractor_for(source).iter_records(ADDITIONS, {"bogus": ["x"]}):
            pass
    assert not source.queries


async def test_errors_carry_the_source_id():
    source = InMemorySource(errors={ADDITIONS.dataset_id: SourceAccessDeniedError("denied")})
    with pytest.raises(SourceAccessDeniedError) as caught:
        await extractor_for(source).extract_page(ADDITIONS)
    assert caught.value.source_id == ADDITIONS.source_id


async def test_check_schema_reports_missing_and_unselected_fields():
    published = [f for f in ADDITIONS.fields if f != "descripcion"] + ["extra_column"]
    check = await extractor_for(InMemorySource(columns=published)).check_schema(ADDITIONS)
    assert not check.compatible
    assert check.missing_fields == ("descripcion",)
    assert check.unselected_fields == ("extra_column",)


async def test_check_availability_reports_each_source():
    suspensions = get_source("secop_contract_suspensions")
    source = InMemorySource(
        rows=[{}], errors={suspensions.dataset_id: SourceAccessDeniedError("denied")}
    )
    results = await extractor_for(source).check_availability([ADDITIONS, suspensions])
    assert [(r.source_id, r.available, r.error) for r in results] == [
        (ADDITIONS.source_id, True, None),
        (suspensions.source_id, False, "Source access denied"),
    ]
    assert all(q.limit == 1 and q.fields for q in source.queries)
