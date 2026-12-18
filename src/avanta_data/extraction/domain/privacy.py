"""Record-level privacy rules applied before any record leaves the extraction layer.

Source-side protections come first: each spec requests only allowlisted fields and profile
sources add conditions that exclude natural persons. The functions in this module cover what a
source-side condition cannot express: deciding, value by value, whether an identifier belongs
to a legal entity.

Heuristic for Colombian legal-entity NITs: after removing separators, a legal entity's NIT has 9
digits starting with 8 or 9 (for example ``900123456`` or ``830010665``), optionally followed by the
verification digit. Citizen ID numbers (cédulas) have up to 8 digits or 10 digits starting with 1,
so they never match. Natural persons who registered a NIT reuse their cédula number, so they do
not match either. A value that cannot be classified is treated as personal and removed.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator

from avanta_data.extraction.domain.records import Record
from avanta_data.extraction.domain.specs import (
    DatasetSpec,
    IdentifierRedaction,
    LegalEntityRowFilter,
)

_SEPARATORS = re.compile(r"[\s.\-,]")
_LEGAL_ENTITY_NIT = re.compile(r"^[89]\d{8}\d?$")


def is_legal_entity_nit(value: object) -> bool:
    """Return whether ``value`` looks like the NIT of a legal entity.

    Args:
        value: Raw identifier as returned by the provider (text or number).

    Returns:
        ``True`` for 9-digit identifiers starting with 8 or 9, with or without verification digit.
    """
    if value is None or isinstance(value, bool):
        return False
    digits = _SEPARATORS.sub("", str(value))
    return bool(_LEGAL_ENTITY_NIT.fullmatch(digits))


def _normalise(text: object) -> str:
    return str(text).strip().upper() if text is not None else ""


def redact_identity(record: Record, rule: IdentifierRedaction) -> None:
    """Blank the identity fields of ``record`` in place unless they identify a legal entity.

    Args:
        record: Record to protect; it is modified in place.
        rule: Redaction rule of the dataset.
    """
    allowed = is_legal_entity_nit(record.get(rule.identifier_field))
    if allowed and rule.document_type_field is not None:
        allowed_types = {_normalise(t) for t in rule.allowed_document_types}
        allowed = _normalise(record.get(rule.document_type_field)) in allowed_types
    if not allowed:
        for name in rule.fields:
            if name in record:
                record[name] = None


def keeps_row(record: Record, rule: LegalEntityRowFilter) -> bool:
    """Return whether ``record`` belongs to a legal entity and may be returned."""
    return is_legal_entity_nit(record.get(rule.identifier_field))


def protect(records: Iterable[Record], spec: DatasetSpec) -> Iterator[Record]:
    """Apply every row filter and redaction rule of ``spec``.

    Args:
        records: Records already restricted to the allowlisted fields.
        spec: Dataset specification.

    Yields:
        The records that may be returned, with identity fields redacted where required.
    """
    for record in records:
        if not all(keeps_row(record, rule) for rule in spec.row_filters):
            continue
        for rule in spec.redactions:
            redact_identity(record, rule)
        yield record
