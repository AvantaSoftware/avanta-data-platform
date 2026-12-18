"""Domain entities: query value objects and the invariants of dataset specs."""

from __future__ import annotations

import pytest

from avanta_data.extraction.domain.query import Condition, Operator, SourceQuery
from avanta_data.extraction.domain.specs import (
    DatasetSpec,
    FieldKind,
    FilterSpec,
    IdentifierRedaction,
    LegalEntityRowFilter,
    Module,
    Provider,
)


def spec(**overrides) -> DatasetSpec:
    values = {
        "source_id": "sample",
        "dataset_id": "abcd-1234",
        "title": "Sample",
        "provider": Provider.DANE,
        "modules": frozenset({Module.REFERENCE}),
        "description": "Sample dataset.",
        "fields": ("a", "b"),
    }
    return DatasetSpec(**{**values, **overrides})


def eq_filter(name: str, field: str) -> FilterSpec:
    return FilterSpec(name, field, Operator.EQ, FieldKind.TEXT, "desc")


def test_conditions_validate_their_values():
    with pytest.raises(ValueError):
        Condition("a", Operator.EQ, ())
    with pytest.raises(ValueError):
        Condition("a", Operator.GTE, ("1", "2"))
    assert Condition("a", Operator.EQ, ("1", "2")).values == ("1", "2")


def test_source_query_page_window():
    query = SourceQuery(fields=("a",))
    assert query.page(limit=10, offset=20).offset == 20
    assert query.limit is None
    with pytest.raises(ValueError):
        query.page(limit=0)


def test_filters_cannot_use_source_only_operators():
    with pytest.raises(ValueError):
        FilterSpec("x", "a", Operator.NE, FieldKind.TEXT, "desc")


def test_a_valid_spec_loads():
    loaded = spec(
        filters=(eq_filter("x", "a"),),
        base_conditions=(Condition("b", Operator.NE, ("y",)),),
        redactions=(IdentifierRedaction("a", ("a", "b")),),
        row_filters=(LegalEntityRowFilter("a"),),
        order_by=("b", ":id"),
        required_filters=("x",),
    )
    assert loaded.filters_by_name["x"].field == "a"
    assert loaded.redacted_fields == {"a", "b"}


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"fields": ()}, "non-empty"),
        ({"fields": ("a", "a")}, "unique"),
        ({"filters": (eq_filter("x", "a"), eq_filter("x", "b"))}, "filter names"),
        ({"filters": (eq_filter("x", "zzz"),)}, "filter fields"),
        ({"base_conditions": (Condition("zzz", Operator.EQ, ("1",)),)}, "condition fields"),
        ({"redactions": (IdentifierRedaction("a", ("a", "zzz")),)}, "redaction fields"),
        ({"redactions": (IdentifierRedaction("a", ("a",), document_type_field="zzz"),)},
         "redaction fields"),
        ({"row_filters": (LegalEntityRowFilter("zzz"),)}, "row filter fields"),
        ({"order_by": ("a",)}, "must end with :id"),
        ({"order_by": ("zzz", ":id")}, "order_by fields"),
        ({"required_filters": ("missing",)}, "required filters"),
    ],
)
def test_broken_specs_are_rejected(overrides, message):
    with pytest.raises(ValueError, match=message):
        spec(**overrides)
