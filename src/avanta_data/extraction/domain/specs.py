"""Dataset specifications: the declarative entities of the source catalog.

A :class:`DatasetSpec` describes everything the use cases need to know about a dataset: where it
lives, which fields may leave the source (an allowlist), which filters callers may use, mandatory
source-side conditions, the pagination order and record-level privacy rules. Adding a dataset means
adding a spec; no extraction code changes.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from avanta_data.extraction.domain.query import ROW_ID, Condition, Operator


class Module(StrEnum):
    """Functional line of the platform that consumes a source."""

    MVP = "mvp"
    """Explainable forecast of contract extensions (original MVP)."""
    CONTRACTOR_PROFILE = "contractor_profile"
    """Legal-entity profile of contractors (context only, never a model feature)."""
    DOCUMENTS = "documents"
    """Metadata of documents published in SECOP II (no file download)."""
    OPPORTUNITIES = "opportunities"
    """Discovery of open, future and non-awarded procurement processes."""
    REFERENCE = "reference"
    """Complementary reference data (investment projects, weather, geography)."""


class Provider(StrEnum):
    """Organisation that publishes the dataset."""

    COLOMBIA_COMPRA_EFICIENTE = "Colombia Compra Eficiente (SECOP)"
    SUPERSOCIEDADES = "Superintendencia de Sociedades"
    RUES = "Registro Único Empresarial y Social (Confecámaras)"
    DNP = "Departamento Nacional de Planeación"
    IDEAM = "Instituto de Hidrología, Meteorología y Estudios Ambientales"
    DANE = "Departamento Administrativo Nacional de Estadística"


class FieldKind(StrEnum):
    """Type of a filterable field, which decides how a filter value is parsed and rendered."""

    TEXT = "text"
    NUMBER = "number"
    DATE = "date"
    BOOLEAN = "boolean"


FILTER_OPERATORS = frozenset({Operator.EQ, Operator.GTE, Operator.LT, Operator.CONTAINS})


@dataclass(frozen=True, slots=True)
class FilterSpec:
    """A filter callers may apply; it is always evaluated at the source.

    Attributes:
        name: Public, English name used by callers, for example ``contract_id``.
        field: Original field name at the provider.
        operator: Comparison applied (``EQ`` accepts several values, matched as "any of").
        kind: Type used to parse the value.
        description: Short English description shown in the API documentation.
    """

    name: str
    field: str
    operator: Operator
    kind: FieldKind
    description: str

    def __post_init__(self) -> None:
        if self.operator not in FILTER_OPERATORS:
            raise ValueError(f"Operator {self.operator} cannot be used by a filter")


@dataclass(frozen=True, slots=True)
class IdentifierRedaction:
    """Blanks provider identity fields unless they belong to a legal entity.

    The identifier is considered a legal entity's NIT when it passes
    :func:`avanta_data.extraction.domain.privacy.is_legal_entity_nit` and, if
    ``document_type_field`` is set, the document type is one of ``allowed_document_types``.
    Otherwise every field in ``fields`` is replaced with ``None`` before the record leaves the
    extraction layer, so citizen ID numbers and natural persons' names are never returned.

    Attributes:
        identifier_field: Field holding the identification number.
        fields: Fields blanked together (the identifier itself and, usually, the name).
        document_type_field: Optional field with the document type (for example ``NIT``).
        allowed_document_types: Document types that may identify a legal entity.
    """

    identifier_field: str
    fields: tuple[str, ...]
    document_type_field: str | None = None
    allowed_document_types: frozenset[str] = frozenset({"NIT"})


@dataclass(frozen=True, slots=True)
class LegalEntityRowFilter:
    """Drops whole records whose identifier is not a legal entity's NIT.

    Used by contractor-profile sources, which must contain legal entities only. It complements
    the source-side ``base_conditions``, which cannot express the NIT check.

    Attributes:
        identifier_field: Field holding the identification number.
    """

    identifier_field: str


@dataclass(frozen=True, slots=True)
class DatasetSpec:
    """Complete description of an extractable dataset.

    Attributes:
        source_id: Stable English identifier used by callers, for example ``secop_contracts``.
        dataset_id: Identifier at the source (Socrata four-by-four), for example ``jbjy-vk9h``.
        title: Original title at the provider.
        provider: Publishing organisation.
        modules: Functional lines that consume the source. A dataset shared by several modules
            has a single spec, hence a single extractor.
        description: English description of what the source contributes.
        fields: Allowlisted fields. Fields outside this list are never requested from the source.
        filters: Filters callers may apply.
        base_conditions: Conditions always applied at the source.
        redactions: Record-level identity redactions.
        row_filters: Record-level filters that drop non-legal-entity rows.
        order_by: Ordering used for offset pagination. It must end with :data:`ROW_ID` so the
            order is total; datasets the source cannot sort by row id efficiently lead with an
            indexed column.
        required_filters: Selective filters of which callers must use at least one (for very
            large datasets that the provider cannot page efficiently otherwise).
        notes: Verified limitations of the source, in English.

    Raises:
        ValueError: The spec breaks one of its invariants (see :meth:`__post_init__`).
    """

    source_id: str
    dataset_id: str
    title: str
    provider: Provider
    modules: frozenset[Module]
    description: str
    fields: tuple[str, ...]
    filters: tuple[FilterSpec, ...] = ()
    base_conditions: tuple[Condition, ...] = ()
    redactions: tuple[IdentifierRedaction, ...] = ()
    row_filters: tuple[LegalEntityRowFilter, ...] = ()
    order_by: tuple[str, ...] = (ROW_ID,)
    required_filters: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        """Check that every referenced field and filter exists, so a broken spec cannot load."""
        fields = set(self.fields)
        problems = []
        if not self.fields or len(fields) != len(self.fields):
            problems.append("fields must be non-empty and unique")
        names = [f.name for f in self.filters]
        if len(names) != len(set(names)):
            problems.append("filter names must be unique")
        referenced = {
            "filter": {f.field for f in self.filters},
            "condition": {c.field for c in self.base_conditions},
            "redaction": {
                name
                for rule in self.redactions
                for name in (rule.identifier_field, *rule.fields, rule.document_type_field)
                if name
            },
            "row filter": {rule.identifier_field for rule in self.row_filters},
        }
        for role, used in referenced.items():
            if unknown := used - fields - {ROW_ID}:
                problems.append(f"{role} fields not allowlisted: {sorted(unknown)}")
        if not self.order_by or self.order_by[-1] != ROW_ID:
            problems.append(f"order_by must end with {ROW_ID}")
        elif unknown := set(self.order_by[:-1]) - fields:
            problems.append(f"order_by fields not allowlisted: {sorted(unknown)}")
        if unknown := set(self.required_filters) - set(names):
            problems.append(f"required filters not declared: {sorted(unknown)}")
        if problems:
            raise ValueError(f"Invalid spec {self.source_id}: {'; '.join(problems)}")

    @property
    def filters_by_name(self) -> dict[str, FilterSpec]:
        """Filters indexed by their public name."""
        return {f.name: f for f in self.filters}

    @property
    def redacted_fields(self) -> frozenset[str]:
        """Fields that may be blanked by the redaction rules."""
        return frozenset(name for rule in self.redactions for name in rule.fields)


@dataclass(frozen=True, slots=True)
class ExcludedDataset:
    """A dataset reviewed and deliberately left out of the catalog.

    Attributes:
        dataset_id: Provider identifier.
        title: Title at the provider (or the name it was known by).
        reason: Verified reason for the exclusion.
        replacement: Dataset used instead, if any.
    """

    dataset_id: str
    title: str
    reason: str
    replacement: str | None = None
