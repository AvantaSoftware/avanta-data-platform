"""SoQL translation (infrastructure): identifiers, literals, conditions and parameters."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

import pytest

from avanta_data.extraction.domain.query import Condition, Operator, SourceQuery
from avanta_data.extraction.infrastructure.socrata.soql import (
    identifier,
    literal,
    render_condition,
    to_params,
)


@pytest.mark.parametrize("name", ["id_contrato", ":id", "a_o_bpin", "recursos_propios_"])
def test_identifier_accepts_socrata_field_names(name):
    assert identifier(name) == name


@pytest.mark.parametrize("name", ["", "id contrato", "x;drop", "Upper", "a)or(1=1", "1abc", "a-b"])
def test_identifier_rejects_anything_else(name):
    with pytest.raises(ValueError):
        identifier(name)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("O'Brien') OR (1=1", "'O''Brien'') OR (1=1'"),
        (Decimal("900123456"), "'900123456'"),
        (Decimal("12.50"), "'12.50'"),
        (date(2026, 1, 2), "'2026-01-02T00:00:00'"),
        (datetime(2026, 1, 2, 3, 4, 5, 999), "'2026-01-02T03:04:05'"),
        (True, "true"),
        (False, "false"),
    ],
)
def test_literals_are_typed_and_escaped(value, expected):
    assert literal(value) == expected


def test_non_finite_numbers_are_rejected():
    with pytest.raises(ValueError):
        literal(Decimal("NaN"))


@pytest.mark.parametrize(
    ("condition", "expected"),
    [
        (Condition("tipo", Operator.EQ, ("a",)), "tipo = 'a'"),
        (Condition("tipo", Operator.EQ, ("a", "b")), "tipo IN ('a', 'b')"),
        (Condition("tipo", Operator.NE, ("a",)), "tipo IS NULL OR tipo <> 'a'"),
        (Condition("tipo", Operator.NE, ("a", "b")), "tipo IS NULL OR tipo NOT IN ('a', 'b')"),
        (Condition("fecha", Operator.GTE, (date(2026, 1, 1),)), "fecha >= '2026-01-01T00:00:00'"),
        (Condition("fecha", Operator.LT, (date(2026, 2, 1),)), "fecha < '2026-02-01T00:00:00'"),
        (Condition("objeto", Operator.CONTAINS, ("vía_%x",)), "upper(objeto) like '%VÍAX%'"),
        (Condition("ok", Operator.EQ, (True,)), "ok = true"),
    ],
)
def test_conditions_are_rendered(condition, expected):
    assert render_condition(condition) == expected


def test_injection_attempts_stay_inside_the_literal():
    rendered = render_condition(Condition("id_contrato", Operator.EQ, ("x' OR '1'='1",)))
    assert rendered == "id_contrato = 'x'' OR ''1''=''1'"


def test_query_parameters():
    query = SourceQuery(
        fields=("a", "b"),
        conditions=(Condition("a", Operator.EQ, ("1",)), Condition("b", Operator.NE, ("2",))),
        order_by=("b", ":id"),
    ).page(limit=50, offset=100)
    assert to_params(query) == {
        "$select": "a,b",
        "$where": "(a = '1') AND (b IS NULL OR b <> '2')",
        "$order": "b,:id",
        "$limit": "50",
        "$offset": "100",
    }


def test_query_parameters_omit_empty_parts():
    assert to_params(SourceQuery(fields=("a",)).page(limit=1)) == {"$select": "a", "$limit": "1"}


def test_unsafe_field_names_never_reach_the_query():
    with pytest.raises(ValueError):
        to_params(SourceQuery(fields=("a; drop",)))
