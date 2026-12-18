"""Translation of domain queries into SoQL parameters for the SODA 2.1 ``/resource`` endpoint.

This is the only place where SoQL is written. Field names come from the catalog and are validated
against a strict identifier pattern; values are typed domain values rendered as escaped literals,
so callers can never inject SoQL.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal

from avanta_data.extraction.domain.query import Condition, ConditionValue, Operator, SourceQuery

# Socrata field names: lowercase letters, digits and underscores; system fields start with ':'.
_IDENTIFIER = re.compile(r"^:?[a-z_][a-z0-9_]*$")


def identifier(name: str) -> str:
    """Validate a field name before it is placed in a SoQL expression.

    Raises:
        ValueError: The name contains characters that are not allowed in a field name.
    """
    if not _IDENTIFIER.fullmatch(name):
        raise ValueError(f"Invalid SoQL field name: {name!r}")
    return name


def literal(value: ConditionValue) -> str:
    """Render a typed value as a SoQL literal.

    Text is single-quoted with quotes doubled, numbers are quoted (SoQL accepts that for numeric
    columns), dates become floating timestamps and booleans ``true``/``false``.

    Raises:
        ValueError: The value is a non-finite number.
    """
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, datetime):
        return _quote(value.replace(tzinfo=None, microsecond=0).isoformat())
    if isinstance(value, date):
        return _quote(datetime(value.year, value.month, value.day).isoformat())
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ValueError(f"Invalid SoQL number: {value!r}")
        return _quote(format(value, "f"))
    return _quote(str(value))


def render_condition(condition: Condition) -> str:
    """Render a domain condition as a SoQL boolean expression."""
    column = identifier(condition.field)
    literals = [literal(value) for value in condition.values]
    match condition.operator:
        case Operator.EQ:
            if len(literals) == 1:
                return f"{column} = {literals[0]}"
            return f"{column} IN ({', '.join(literals)})"
        case Operator.NE:
            if len(literals) == 1:
                return f"{column} IS NULL OR {column} <> {literals[0]}"
            return f"{column} IS NULL OR {column} NOT IN ({', '.join(literals)})"
        case Operator.GTE:
            return f"{column} >= {literals[0]}"
        case Operator.LT:
            return f"{column} < {literals[0]}"
        case Operator.CONTAINS:
            # SoQL ``like`` has no escape clause, so its wildcards are removed from the value.
            text = str(condition.values[0]).replace("%", "").replace("_", "").upper()
            return f"upper({column}) like {_quote('%' + text + '%')}"


def to_params(query: SourceQuery) -> dict[str, str]:
    """Render a domain query as SODA 2.1 query string parameters.

    Each condition is wrapped in parentheses and the conditions are joined with ``AND``.
    """
    params = {"$select": ",".join(identifier(name) for name in query.fields)}
    if query.conditions:
        params["$where"] = " AND ".join(f"({render_condition(c)})" for c in query.conditions)
    if query.order_by:
        params["$order"] = ",".join(identifier(name) for name in query.order_by)
    if query.limit is not None:
        params["$limit"] = str(query.limit)
    if query.offset:
        params["$offset"] = str(query.offset)
    return params


def _quote(text: str) -> str:
    return "'" + text.replace("'", "''") + "'"
