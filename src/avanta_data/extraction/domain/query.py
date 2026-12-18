"""Source-agnostic description of what to read from a dataset.

A :class:`SourceQuery` says which fields, conditions, order and page window are wanted. Each
infrastructure adapter translates it into its own query language (SoQL for Socrata), so neither the
catalog nor the use cases ever build provider-specific queries.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

ConditionValue = str | Decimal | bool | date | datetime

ROW_ID = ":id"
"""Name of the stable row identifier every source must be able to order by."""


class Operator(StrEnum):
    """Comparison applied by a condition."""

    EQ = "eq"
    """Equal to any of the values."""
    NE = "ne"
    """Different from every value (rows where the field is empty are kept)."""
    GTE = "gte"
    """Greater than or equal to the value (inclusive lower bound)."""
    LT = "lt"
    """Strictly lower than the value (exclusive upper bound)."""
    CONTAINS = "contains"
    """Contains the text value, ignoring case."""


SINGLE_VALUE_OPERATORS = frozenset({Operator.GTE, Operator.LT, Operator.CONTAINS})


@dataclass(frozen=True, slots=True)
class Condition:
    """A condition evaluated by the source.

    Attributes:
        field: Original field name at the source.
        operator: Comparison applied.
        values: Typed values; single-value operators take exactly one.
    """

    field: str
    operator: Operator
    values: tuple[ConditionValue, ...]

    def __post_init__(self) -> None:
        if not self.values:
            raise ValueError("A condition needs at least one value")
        if self.operator in SINGLE_VALUE_OPERATORS and len(self.values) != 1:
            raise ValueError(f"Operator {self.operator} takes exactly one value")


@dataclass(frozen=True, slots=True)
class SourceQuery:
    """Immutable description of a read.

    Attributes:
        fields: Fields to return.
        conditions: Conditions combined with AND.
        order_by: Total order of the rows (ends with :data:`ROW_ID`).
        limit: Maximum rows to return; ``None`` lets the source decide.
        offset: Rows to skip.
    """

    fields: tuple[str, ...]
    conditions: tuple[Condition, ...] = ()
    order_by: tuple[str, ...] = ()
    limit: int | None = None
    offset: int = 0

    def page(self, *, limit: int, offset: int = 0) -> SourceQuery:
        """Return a copy restricted to the given page window."""
        if limit < 1 or offset < 0:
            raise ValueError("limit must be >= 1 and offset >= 0")
        return replace(self, limit=limit, offset=offset)
