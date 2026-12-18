"""Integrity of the source catalog: identifiers, allowlists, filters and privacy guarantees."""

from __future__ import annotations

import re

import pytest

from avanta_data.extraction.catalog import (
    CATALOG,
    EXCLUDED_DATASETS,
    get_source,
    list_sources,
)
from avanta_data.extraction.domain.errors import UnknownSourceError
from avanta_data.extraction.domain.specs import Module
from avanta_data.extraction.infrastructure.socrata.soql import identifier

SPEC_IDS = [spec.source_id for spec in CATALOG]

# Fields that would expose contact data, officials or bank details: never allowlisted.
FORBIDDEN_FIELD_FRAGMENTS = (
    "correo", "telefono", "tel_fono", "fax", "representante", "supervisor", "ordenador",
    "cuenta", "banco", "usuario", "contacto", "primer_nombre", "segundo_nombre", "apellido",
    "notas", "direccion", "direcci_n", "autor", "aprobado_por",
    "adjudicador", "g_nero", "nacionalidad",
)  # fmt: skip

# Exact names of personal fields whose fragments also appear in harmless names (totalbeneficiario).
FORBIDDEN_FIELDS = {"asegurado", "beneficiario", "usuario_pago", "cufe"}

# Identity fields of providers/contractors: allowed only behind a redaction rule.
IDENTITY_FIELDS = {
    "documento_proveedor", "proveedor_adjudicado", "nombre_proveedor", "nit_proveedor",
    "proveedor", "nit_del_proveedor", "nit_del_proveedor_adjudicado", "nombre_del_proveedor",
    "documento_contratista", "nombre_contratista", "nit_participante", "nombre_participante",
    "nit_grupo", "nombre_grupo", "nombre_proveedor_objeto_de",
}  # fmt: skip


def test_source_ids_are_unique_english_snake_case():
    assert len(SPEC_IDS) == len(set(SPEC_IDS))
    for source_id in SPEC_IDS:
        assert re.fullmatch(r"[a-z][a-z0-9_]*", source_id), source_id


def test_dataset_ids_are_unique_socrata_identifiers():
    dataset_ids = [spec.dataset_id for spec in CATALOG]
    assert len(dataset_ids) == len(set(dataset_ids)), "a dataset must have a single extractor"
    for dataset_id in dataset_ids:
        assert re.fullmatch(r"[a-z0-9]{4}-[a-z0-9]{4}", dataset_id)


def test_verified_corrections_are_applied():
    dataset_ids = {spec.dataset_id for spec in CATALOG}
    assert {"d9na-abhe", "h4m3-b4e2", "f8va-cf4m"} <= dataset_ids
    excluded = {item.dataset_id for item in EXCLUDED_DATASETS}
    assert excluded == {"6sji-yk9b", "e2u2-swiw"}
    assert not excluded & dataset_ids


def test_every_requested_source_is_catalogued():
    expected = {
        # Original MVP
        "jbjy-vk9h", "u8cx-r425", "u99c-7mfm", "cb9c-h8sn", "p6dx-8zbt", "it5q-hg94",
        "4n4q-k399", "mfmm-jqmq", "gjp9-cutm", "ibyt-yi2f", "uymx-8p3j", "gra4-pcp2",
        # Contractor profile
        "pfdp-zks5", "prwj-nzxa", "6hqw-m3dm", "c82u-588k", "qmzu-gj57",
        # Documents
        "dmgg-8hin", "nbae-kzan", "3skv-9na7", "kgcd-kt7i",
        # Opportunities
        "wi7w-2nvm", "b28v-edj8", "hgi6-6wh3", "ceth-n4bn", "9sue-ezhx", "b6m4-qgqv",
        "skc9-met7", "cwhv-7fnp",
        # Reference (DNP, IDEAM, DIVIPOLA)
        "cf9k-55fw", "v4ap-cvae", "s54a-sgyg", "hp9r-jxuu", "gdxc-w37w", "vcjz-niiq",
    }  # fmt: skip
    assert expected <= {spec.dataset_id for spec in CATALOG}


@pytest.mark.parametrize("spec", CATALOG, ids=SPEC_IDS)
def test_fields_and_filters_are_valid_socrata_names(spec):
    # Uniqueness and cross-references are DatasetSpec invariants (test_extraction_domain.py).
    for name in spec.fields:
        identifier(name)
    for filter_spec in spec.filters:
        assert re.fullmatch(r"[a-z][a-z0-9_]*", filter_spec.name)
        assert filter_spec.description


@pytest.mark.parametrize("spec", CATALOG, ids=SPEC_IDS)
def test_no_contact_official_or_bank_fields_are_selected(spec):
    for name in spec.fields:
        assert not any(fragment in name for fragment in FORBIDDEN_FIELD_FRAGMENTS), name
        assert name not in FORBIDDEN_FIELDS, name


@pytest.mark.parametrize("spec", CATALOG, ids=SPEC_IDS)
def test_identity_fields_are_always_redacted(spec):
    exposed = (set(spec.fields) & IDENTITY_FIELDS) - spec.redacted_fields
    assert not exposed, f"{spec.source_id} exposes identity fields without redaction: {exposed}"


def test_contractor_profiles_contain_legal_entities_only():
    for spec in list_sources(Module.CONTRACTOR_PROFILE):
        assert spec.row_filters, spec.source_id


def test_shared_sources_have_a_single_spec():
    processes = get_source("secop_processes")
    contracts = get_source("secop_contracts")
    assert {Module.MVP, Module.OPPORTUNITIES} <= processes.modules
    assert {Module.MVP, Module.OPPORTUNITIES} <= contracts.modules


def test_list_sources_filters_by_module():
    assert len(list_sources()) == len(CATALOG)
    documents = list_sources(Module.DOCUMENTS)
    assert {spec.source_id for spec in documents} == {
        f"secop_document_references_{period}"
        for period in ("2026", "2025", "2024", "2023", "2022", "until_2021")
    }


def test_get_source_rejects_unknown_ids():
    with pytest.raises(UnknownSourceError):
        get_source("secop_unknown")
