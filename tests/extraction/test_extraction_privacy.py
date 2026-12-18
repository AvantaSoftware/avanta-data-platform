"""Privacy policy (domain): legal-entity NIT detection, identity redaction and row filters."""

from __future__ import annotations

import pytest

from avanta_data.extraction.catalog import get_source
from avanta_data.extraction.domain.privacy import is_legal_entity_nit, protect, redact_identity
from avanta_data.extraction.domain.specs import IdentifierRedaction


@pytest.mark.parametrize(
    "value",
    ["900123456", "830010665", "8999990619", "900.123.456-7", "901 283 442", 900466375],
)
def test_legal_entity_nits_are_recognised(value):
    assert is_legal_entity_nit(value)


@pytest.mark.parametrize(
    "value",
    [
        "52434757",  # 8-digit citizen ID
        "1061370119",  # 10-digit citizen ID (starts with 1)
        "123456789",  # 9 digits not starting with 8 or 9
        "91541987",  # 8 digits starting with 9
        "90012345678",  # too long
        "0000000000000",
        "AB123",
        "",
        None,
        True,
    ],
)
def test_other_identifiers_are_treated_as_personal(value):
    assert not is_legal_entity_nit(value)


RULE = IdentifierRedaction(
    identifier_field="documento_proveedor",
    fields=("documento_proveedor", "proveedor_adjudicado"),
    document_type_field="tipodocproveedor",
)


def test_redaction_keeps_legal_entities():
    record = {"documento_proveedor": "901788894", "proveedor_adjudicado": "ACME SAS",
              "tipodocproveedor": "NIT"}
    redact_identity(record, RULE)
    assert record["documento_proveedor"] == "901788894"
    assert record["proveedor_adjudicado"] == "ACME SAS"


@pytest.mark.parametrize(
    ("document", "document_type"),
    [
        ("1061370119", "Cédula de Ciudadanía"),
        ("901788894", "Cédula de Ciudadanía"),  # pattern matches but the type is personal
        ("52434757", "NIT"),  # natural person registered with a NIT (their ID number)
        (None, None),
    ],
)
def test_redaction_blanks_natural_persons(document, document_type):
    record = {"documento_proveedor": document, "proveedor_adjudicado": "JUAN PÉREZ",
              "tipodocproveedor": document_type, "valor": "10"}
    redact_identity(record, RULE)
    assert record["documento_proveedor"] is None
    assert record["proveedor_adjudicado"] is None
    assert record["tipodocproveedor"] == document_type
    assert record["valor"] == "10"


def test_protect_drops_rows_of_non_legal_entities():
    spec = get_source("secop_suppliers")
    rows = [
        {"nit": "901283442", "nombre": "PROA IA SAS"},
        {"nit": "1121955310", "nombre": "A PERSON"},
        {"nit": None, "nombre": "UNKNOWN"},
    ]
    assert [r["nombre"] for r in protect(rows, spec)] == ["PROA IA SAS"]


def test_protect_applies_every_redaction_rule():
    spec = get_source("secop_supplier_groups")
    row = {
        "nit_grupo": "901999888", "nombre_grupo": "CONSORCIO VIAL",
        "nit_participante": "79123456", "nombre_participante": "A PERSON",
    }
    [protected] = protect([row], spec)
    assert protected["nombre_grupo"] == "CONSORCIO VIAL"
    assert protected["nit_participante"] is None
    assert protected["nombre_participante"] is None
