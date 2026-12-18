"""Validation of caller filters and their translation into domain conditions.

Callers refer to filters by their public name (see each :class:`FilterSpec`) and pass raw values,
either as strings (HTTP query parameters) or as native Python values (Airflow/Celery callers).
Values are parsed according to the filter kind into typed :class:`Condition` values; rendering
them in a query language (and escaping them) is the job of the source adapter.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from avanta_data.extraction.domain.errors import InvalidRequestError
from avanta_data.extraction.domain.query import (
    SINGLE_VALUE_OPERATORS,
    Condition,
    ConditionValue,
)
from avanta_data.extraction.domain.specs import DatasetSpec, FieldKind, FilterSpec

FilterValue = str | int | float | Decimal | bool | date | datetime
FilterValues = Mapping[str, Sequence[FilterValue]]

MAX_TEXT_LENGTH = 300
MAX_VALUES_PER_FILTER = 100
_TRUE = {"true", "1", "yes", "si", "sí"}
_FALSE = {"false", "0", "no"}


def parse_filter_expressions(expressions: Iterable[str]) -> dict[str, list[str]]:
    """Parse ``name:value`` expressions (HTTP ``filter`` parameters) into a filter mapping.

    The value is everything after the first colon, so it may contain colons (timestamps).

    Args:
        expressions: Expressions such as ``contract_type:Obra``.

    Returns:
        Values grouped by filter name, in the given order.

    Raises:
        InvalidRequestError: An expression has no colon or an empty name.
    """
    parsed: dict[str, list[str]] = {}
    for expression in expressions:
        name, separator, value = expression.partition(":")
        if not separator or not name.strip():
            raise InvalidRequestError(f"Filter must look like 'name:value', got {expression!r}")
        parsed.setdefault(name.strip(), []).append(value.strip())
    return parsed


def build_conditions(spec: DatasetSpec, filters: FilterValues | None) -> list[Condition]:
    """Translate caller filters into source-side conditions for ``spec``.

    Args:
        spec: Dataset specification declaring the allowed filters.
        filters: Values grouped by filter name.

    Returns:
        One condition per filter name that has values.

    Raises:
        InvalidRequestError: Unknown filter, malformed value, too many values, or none of the
            source's required filters.
    """
    filters = {name: values for name, values in (filters or {}).items() if values}
    allowed = spec.filters_by_name
    if unknown := sorted(set(filters) - set(allowed)):
        raise InvalidRequestError(
            f"Unknown filter(s) for {spec.source_id}: {', '.join(unknown)}. "
            f"Allowed: {', '.join(sorted(allowed)) or 'none'}",
            source_id=spec.source_id,
        )
    if spec.required_filters and not set(filters) & set(spec.required_filters):
        raise InvalidRequestError(
            f"Source {spec.source_id} is too large to extract without a selective filter; "
            f"use at least one of: {', '.join(spec.required_filters)}",
            source_id=spec.source_id,
        )
    return [_condition(spec, allowed[name], values) for name, values in filters.items()]


def _condition(spec: DatasetSpec, filter_spec: FilterSpec, values: Sequence[FilterValue]
               ) -> Condition:
    def invalid(reason: str) -> InvalidRequestError:
        return InvalidRequestError(
            f"Invalid value for filter {filter_spec.name} ({filter_spec.kind}): {reason}",
            source_id=spec.source_id,
        )

    if len(values) > MAX_VALUES_PER_FILTER:
        raise invalid(f"at most {MAX_VALUES_PER_FILTER} values are accepted")
    if filter_spec.operator in SINGLE_VALUE_OPERATORS and len(values) > 1:
        raise invalid("a single value is accepted")
    try:
        parsed = tuple(_parse(filter_spec.kind, value) for value in values)
    except (ValueError, InvalidOperation) as exc:
        raise invalid(str(exc)) from exc
    return Condition(filter_spec.field, filter_spec.operator, parsed)


def _parse(kind: FieldKind, value: FilterValue) -> ConditionValue:
    match kind:
        case FieldKind.TEXT:
            return _text(value)
        case FieldKind.NUMBER:
            return _number(value)
        case FieldKind.DATE:
            return _date(value)
        case FieldKind.BOOLEAN:
            return _bool(value)


def _text(value: FilterValue) -> str:
    text = str(value).strip()
    if not text:
        raise ValueError("empty value")
    if len(text) > MAX_TEXT_LENGTH:
        raise ValueError(f"longer than {MAX_TEXT_LENGTH} characters")
    return text


def _number(value: FilterValue) -> Decimal:
    if isinstance(value, bool):
        raise ValueError("expected a number")
    number = Decimal(str(value).strip())
    if not number.is_finite():
        raise ValueError("expected a finite number")
    return number


def _date(value: FilterValue) -> date | datetime:
    if isinstance(value, (date, datetime)):
        return value
    text = str(value).strip()
    try:
        return date.fromisoformat(text) if len(text) == 10 else datetime.fromisoformat(text)
    except ValueError:
        raise ValueError("expected an ISO date (YYYY-MM-DD) or datetime") from None


def _bool(value: FilterValue) -> bool:
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in _TRUE:
        return True
    if text in _FALSE:
        return False
    raise ValueError("expected true or false")
