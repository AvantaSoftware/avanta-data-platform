"""Caller filters (application): parsing, validation and translation into domain conditions."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

import pytest

from avanta_data.extraction.application.filters import build_conditions, parse_filter_expressions
from avanta_data.extraction.catalog import get_source
from avanta_data.extraction.domain.errors import InvalidRequestError
from avanta_data.extraction.domain.query import Condition, Operator

CONTRACTS = get_source("secop_contracts")


def test_parse_filter_expressions_groups_values_and_keeps_colons():
    parsed = parse_filter_expressions(
        ["contract_type:Obra", "contract_type:Consultoría", "signed_from:2026-01-01T10:30:00"]
    )
    assert parsed == {
        "contract_type": ["Obra", "Consultoría"],
        "signed_from": ["2026-01-01T10:30:00"],
    }


@pytest.mark.parametrize("expression", ["contract_type", ":Obra", "  :x"])
def test_parse_filter_expressions_rejects_malformed(expression):
    with pytest.raises(InvalidRequestError):
        parse_filter_expressions([expression])


@pytest.mark.parametrize(
    ("filters", "expected"),
    [
        ({"contract_type": ["Obra", "Interventoría"]},
         Condition("tipo_de_contrato", Operator.EQ, ("Obra", "Interventoría"))),
        ({"signed_from": ["2026-01-01"]},
         Condition("fecha_de_firma", Operator.GTE, (date(2026, 1, 1),))),
        ({"signed_to": ["2026-02-01T08:00:00"]},
         Condition("fecha_de_firma", Operator.LT, (datetime(2026, 2, 1, 8),))),
        ({"entity_nit": ["899999034"]},
         Condition("nit_entidad", Operator.EQ, (Decimal("899999034"),))),
        ({"object_contains": [" pavimentación "]},
         Condition("objeto_del_contrato", Operator.CONTAINS, ("pavimentación",))),
    ],
)
def test_filters_become_typed_conditions(filters, expected):
    assert build_conditions(CONTRACTS, filters) == [expected]


@pytest.mark.parametrize(("raw", "expected"), [("true", True), ("No", False), (True, True)])
def test_boolean_filters(raw, expected):
    [condition] = build_conditions(get_source("secop_sanctions"), {"applied_guarantees": [raw]})
    assert condition.values == (expected,)


def test_empty_value_lists_are_ignored():
    assert build_conditions(CONTRACTS, {"contract_type": []}) == []


@pytest.mark.parametrize(
    "filters",
    [
        {"unknown": ["x"]},
        {"signed_from": ["17/12/2026"]},
        {"entity_nit": ["nine"]},
        {"entity_nit": ["Infinity"]},
        {"entity_nit": [True]},
        {"signed_from": ["2026-01-01", "2026-02-01"]},
        {"contract_id": [""]},
        {"contract_id": ["x" * 301]},
        {"contract_id": ["x"] * 101},
    ],
)
def test_invalid_filters_are_rejected(filters):
    with pytest.raises(InvalidRequestError):
        build_conditions(CONTRACTS, filters)


def test_unknown_filter_error_lists_the_allowed_filters():
    with pytest.raises(InvalidRequestError, match="contract_type"):
        build_conditions(CONTRACTS, {"bogus": ["1"]})


def test_sources_with_required_filters_reject_requests_without_them():
    precipitation = get_source("ideam_precipitation")
    with pytest.raises(InvalidRequestError, match="observed_from"):
        build_conditions(precipitation, {})
    with pytest.raises(InvalidRequestError, match="selective filter"):
        build_conditions(precipitation, {"station_code": ["0021205012"]})
    assert build_conditions(precipitation, {"observed_from": ["2026-12-01"]})
