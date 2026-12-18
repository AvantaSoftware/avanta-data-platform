"""Catalog of the authorised sources of the extraction layer.

Every dataset identifier, field and value used here was verified against datos.gov.co on
2026-12-17 (metadata, column types and sample rows). Field names keep the provider's original
spelling because they are sent to the SODA API as is.

This module is pure data built from domain entities: it never writes provider queries.

Privacy: each ``fields`` tuple is an allowlist. Contact data, legal representatives, supervisors,
spending officers, bank accounts and free-text notes are never selected. Provider names and
identification numbers are returned only when they belong to a legal entity (see
:mod:`avanta_data.extraction.domain.privacy`); contractor-profile sources exclude natural persons at
the source and again record by record.
"""

from __future__ import annotations

from avanta_data.extraction.domain.query import Condition, Operator
from avanta_data.extraction.domain.specs import (
    DatasetSpec,
    ExcludedDataset,
    FieldKind,
    FilterSpec,
    IdentifierRedaction,
    LegalEntityRowFilter,
    Module,
    Provider,
)

SECOP = Provider.COLOMBIA_COMPRA_EFICIENTE
MVP = frozenset({Module.MVP})
SHARED = frozenset({Module.MVP, Module.OPPORTUNITIES})
OPPORTUNITIES = frozenset({Module.OPPORTUNITIES})
PROFILE = frozenset({Module.CONTRACTOR_PROFILE})
DOCUMENTS = frozenset({Module.DOCUMENTS})
REFERENCE = frozenset({Module.REFERENCE})


# --- Filter helpers ----------------------------------------------------------------------------


def text(name: str, field: str, description: str) -> FilterSpec:
    """Equality filter on a text field (repeat it to match several values)."""
    return FilterSpec(name, field, Operator.EQ, FieldKind.TEXT, description)


def number(name: str, field: str, description: str) -> FilterSpec:
    """Equality filter on a numeric field (repeat it to match several values)."""
    return FilterSpec(name, field, Operator.EQ, FieldKind.NUMBER, description)


def flag(name: str, field: str, description: str) -> FilterSpec:
    """Equality filter on a checkbox (boolean) field."""
    return FilterSpec(name, field, Operator.EQ, FieldKind.BOOLEAN, description)


def search(name: str, field: str, description: str) -> FilterSpec:
    """Case-insensitive substring filter on a text field."""
    return FilterSpec(name, field, Operator.CONTAINS, FieldKind.TEXT, description)


def minimum(name: str, field: str, description: str) -> FilterSpec:
    """Inclusive lower bound on a numeric field."""
    return FilterSpec(name, field, Operator.GTE, FieldKind.NUMBER, description)


def date_range(prefix: str, field: str, label: str) -> tuple[FilterSpec, FilterSpec]:
    """``<prefix>_from`` (inclusive) and ``<prefix>_to`` (exclusive) filters on a date field."""
    return (
        FilterSpec(f"{prefix}_from", field, Operator.GTE, FieldKind.DATE, f"{label} on or after"),
        FilterSpec(f"{prefix}_to", field, Operator.LT, FieldKind.DATE, f"{label} before"),
    )


def provider_identity(identifier_field: str, *fields: str, document_type_field: str | None = None
                      ) -> IdentifierRedaction:
    """Redaction rule keeping a provider's identity only when it is a legal entity."""
    return IdentifierRedaction(
        identifier_field=identifier_field,
        fields=(identifier_field, *fields),
        document_type_field=document_type_field,
    )


CONTRACT_ID = text("contract_id", "id_contrato", "SECOP II contract id, e.g. CO1.PCCNTR.123")
DOC_NOTE = (
    "No document-type field exists; the type must be inferred later from the description, "
    "file name or extension.",
    "Download URLs are returned as metadata only. SECOP II answers HTTP 403 to automated "
    "downloads; PDF download is out of scope.",
    "File names and descriptions are free text entered by entities and may mention people.",
)


# --- Original MVP: explainable forecast of contract extensions -----------------------------------

SECOP_CONTRACTS = DatasetSpec(
    source_id="secop_contracts",
    dataset_id="jbjy-vk9h",
    title="SECOP II - Contratos Electrónicos",
    provider=SECOP,
    modules=SHARED,
    description="Electronic contracts: identifiers, object, entity, contractor type, modality, "
    "status, values, dates, payments, advances and funding sources.",
    fields=(
        "id_contrato", "referencia_del_contrato", "proceso_de_compra", "nombre_entidad",
        "nit_entidad", "codigo_entidad", "departamento", "ciudad", "localizaci_n", "orden",
        "sector", "rama", "entidad_centralizada", "estado_contrato",
        "codigo_de_categoria_principal", "descripcion_del_proceso", "objeto_del_contrato",
        "tipo_de_contrato", "modalidad_de_contratacion", "justificacion_modalidad_de",
        "fecha_de_firma", "fecha_de_inicio_del_contrato", "fecha_de_fin_del_contrato",
        "duraci_n_del_contrato", "condiciones_de_entrega", "el_contrato_puede_ser_prorrogado",
        "fecha_de_notificaci_n_de_prorrogaci_n", "dias_adicionados", "tipodocproveedor",
        "documento_proveedor", "proveedor_adjudicado", "codigo_proveedor", "es_grupo", "es_pyme",
        "habilita_pago_adelantado", "liquidaci_n", "fecha_inicio_liquidacion",
        "fecha_fin_liquidacion", "origen_de_los_recursos", "destino_gasto", "valor_del_contrato",
        "valor_de_pago_adelantado", "valor_facturado", "valor_pendiente_de_pago", "valor_pagado",
        "valor_amortizado", "valor_pendiente_de", "valor_pendiente_de_ejecucion", "saldo_cdp",
        "saldo_vigencia", "presupuesto_general_de_la_nacion_pgn",
        "sistema_general_de_participaciones", "sistema_general_de_regal_as",
        "recursos_propios_alcald_as_gobernaciones_y_resguardos_ind_genas_",
        "recursos_de_credito", "recursos_propios", "espostconflicto", "urlproceso",
        "ultima_actualizacion",
    ),
    filters=(
        CONTRACT_ID,
        text("process_id", "proceso_de_compra", "Procurement portfolio id, e.g. CO1.BDOS.123"),
        number("entity_nit", "nit_entidad", "NIT of the contracting entity"),
        number("entity_code", "codigo_entidad", "SECOP code of the contracting entity"),
        text("contract_type", "tipo_de_contrato", "Contract type, e.g. Obra"),
        text("contract_status", "estado_contrato", "Contract status"),
        text("procurement_method", "modalidad_de_contratacion", "Procurement modality"),
        text("department", "departamento", "Department of the contracting entity"),
        text("provider_code", "codigo_proveedor", "SECOP code of the awarded provider"),
        text("category_code", "codigo_de_categoria_principal", "Main UNSPSC category code"),
        search("object_contains", "objeto_del_contrato", "Text contained in the contract object"),
        *date_range("signed", "fecha_de_firma", "Signature date"),
        *date_range("start", "fecha_de_inicio_del_contrato", "Contract start date"),
        *date_range("updated", "ultima_actualizacion", "Last update in SECOP"),
    ),
    redactions=(
        provider_identity(
            "documento_proveedor", "proveedor_adjudicado", document_type_field="tipodocproveedor"
        ),
    ),
    notes=(
        "About 85% of contracts are awarded to natural persons (citizen ID); their name and ID "
        "are blanked. codigo_proveedor (a SECOP system code) is kept as join key.",
    ),
)

SECOP_CONTRACT_MODIFICATIONS = DatasetSpec(
    source_id="secop_contract_modifications",
    dataset_id="u8cx-r425",
    title="SECOP II - Modificaciones a contratos",
    provider=SECOP,
    modules=MVP,
    description="Contract modifications: type/purpose, extended days, value, description and "
    "dates.",
    fields=(
        "identificador", "id_contrato", "identificador_modificacion", "estado_modificacion",
        "proposito_modificacion", "descripcion", "dias_extendidos", "valor_modificacion",
        "fecha_de_aprobacion", "fecha_creacion", "fecha_inicio_contrato", "fecha_fin_contrato",
        "fecha_inicio_entrega", "fecha_fin_entrega", "liquidacion", "fecha_inicio_liquidacion",
        "fecha_fin_liquidacion", "metodo_pago", "codigo_bpin", "a_o_bpin", "numero_version",
        "fecha_version", "version_anterior_del_contrato", "identificador_requerimiento",
        "fuente_del_registro", "fecha_de_carga",
    ),
    filters=(
        CONTRACT_ID,
        text("modification_status", "estado_modificacion", "Modification status"),
        text("purpose", "proposito_modificacion", "Modification purpose"),
        *date_range("approved", "fecha_de_aprobacion", "Approval date"),
        *date_range("created", "fecha_creacion", "Creation date"),
        *date_range("updated", "fecha_de_carga", "Load date"),
    ),
    notes=("There is no dedicated justification field; it is part of 'descripcion'.",),
)

SECOP_CONTRACT_SUSPENSIONS = DatasetSpec(
    source_id="secop_contract_suspensions",
    dataset_id="u99c-7mfm",
    title="SECOP II - Suspensiones de Contratos",
    provider=SECOP,
    modules=MVP,
    description="Contract suspensions and resumptions with creation/approval dates and purpose.",
    fields=(
        "id_contrato", "tipo", "fecha_de_creacion", "fecha_de_aprobacion",
        "proposito_de_la_modificacion", "fecha_de_inicio_del_contrato",
        "fecha_de_fin_del_contrato",
    ),
    filters=(
        CONTRACT_ID,
        text("suspension_type", "tipo", "Suspension or resumption"),
        *date_range("created", "fecha_de_creacion", "Creation date"),
        *date_range("approved", "fecha_de_aprobacion", "Approval date"),
    ),
)

SECOP_CONTRACT_ADDITIONS = DatasetSpec(
    source_id="secop_contract_additions",
    dataset_id="cb9c-h8sn",
    title="SECOP II - Adiciones",
    provider=SECOP,
    modules=MVP,
    description="Contract additions: type, description and references.",
    fields=("identificador", "id_contrato", "tipo", "descripcion", "fecharegistro"),
    filters=(
        CONTRACT_ID,
        text("addition_type", "tipo", "Addition type"),
        *date_range("registered", "fecharegistro", "Registration date"),
    ),
)

SECOP_PROCESSES = DatasetSpec(
    source_id="secop_processes",
    dataset_id="p6dx-8zbt",
    title="SECOP II - Procesos de Contratación",
    provider=SECOP,
    modules=SHARED,
    description="Procurement processes: identification, phase and status, modality, UNSPSC "
    "categories, entity and location, base price, duration, publication, last update and bid "
    "deadline dates, competition counters and award data.",
    fields=(
        "id_del_proceso", "referencia_del_proceso", "id_del_portafolio", "ppi",
        "nombre_del_procedimiento", "descripci_n_del_procedimiento", "entidad", "nit_entidad",
        "codigo_entidad", "departamento_entidad", "ciudad_entidad", "ordenentidad",
        "entidad_centralizada", "nombre_de_la_unidad_de", "ciudad_de_la_unidad_de", "fase",
        "estado_del_procedimiento", "id_estado_del_procedimiento",
        "estado_de_apertura_del_proceso", "estado_resumen", "modalidad_de_contratacion",
        "justificaci_n_modalidad_de", "tipo_de_contrato", "subtipo_de_contrato",
        "codigo_principal_de_categoria", "categorias_adicionales", "precio_base", "duracion",
        "unidad_de_duracion", "fecha_de_publicacion_del", "fecha_de_ultima_publicaci",
        "fecha_de_publicacion", "fecha_de_publicacion_fase", "fecha_de_publicacion_fase_1",
        "fecha_de_publicacion_fase_2", "fecha_de_publicacion_fase_3", "fecha_de_recepcion_de",
        "fecha_de_apertura_de_respuesta", "fecha_de_apertura_efectiva", "proveedores_invitados",
        "proveedores_con_invitacion", "visualizaciones_del", "proveedores_que_manifestaron",
        "respuestas_al_procedimiento", "respuestas_externas", "conteo_de_respuestas_a_ofertas",
        "proveedores_unicos_con", "numero_de_lotes", "adjudicado", "id_adjudicacion",
        "fecha_adjudicacion", "valor_total_adjudicacion", "codigoproveedor",
        "nit_del_proveedor_adjudicado", "nombre_del_proveedor", "departamento_proveedor",
        "ciudad_proveedor", "urlproceso",
    ),
    filters=(
        text("process_id", "id_del_proceso", "Process id, e.g. CO1.REQ.123"),
        text("process_reference", "referencia_del_proceso", "Process reference"),
        text("portfolio_id", "id_del_portafolio", "Portfolio id, e.g. CO1.BDOS.123"),
        number("entity_nit", "nit_entidad", "NIT of the contracting entity"),
        number("entity_code", "codigo_entidad", "SECOP code of the contracting entity"),
        text("department", "departamento_entidad", "Department of the entity"),
        text("city", "ciudad_entidad", "City of the entity"),
        text("phase", "fase", "Process phase"),
        text("procedure_status", "estado_del_procedimiento", "Procedure status"),
        text("opening_status", "estado_de_apertura_del_proceso", "Opening status"),
        text("procurement_method", "modalidad_de_contratacion", "Procurement modality"),
        text("contract_type", "tipo_de_contrato", "Contract type, e.g. Obra"),
        text("awarded", "adjudicado", "Whether the process was awarded (Si/No)"),
        text("category_code", "codigo_principal_de_categoria", "Main UNSPSC category code"),
        search("name_contains", "nombre_del_procedimiento", "Text contained in the name"),
        search("description_contains", "descripci_n_del_procedimiento",
               "Text contained in the description"),
        minimum("base_price_min", "precio_base", "Minimum base price"),
        *date_range("published", "fecha_de_publicacion_del", "Publication date"),
        *date_range("updated", "fecha_de_ultima_publicaci", "Last publication date"),
        *date_range("bid_deadline", "fecha_de_recepcion_de", "Bid reception deadline"),
    ),
    redactions=(provider_identity("nit_del_proveedor_adjudicado", "nombre_del_proveedor"),),
    notes=(
        "Lots and items are not available as structured data (only 'numero_de_lotes').",
        "Participation requirements are not published as structured fields.",
        "Document references are obtained from the secop_document_references_* sources by "
        "process id.",
        "'Not awarded' does not mean 'currently accepting bids'; that distinction belongs to "
        "the transformation stage.",
    ),
)

SECOP_SANCTIONS = DatasetSpec(
    source_id="secop_sanctions",
    dataset_id="it5q-hg94",
    title="SECOPII - Multas y Sanciones",
    provider=SECOP,
    modules=MVP,
    description="SECOP II fines and sanctions: type, status, values, dates, contract references "
    "and aplico_garantias.",
    fields=(
        "id_proceso", "referencia_proceso", "id_contrato", "codigo_entidad_creadora",
        "nombre_entidad_creadora", "as_codigo_proveedor_objeto", "valor", "valor_pagado",
        "fecha_evento", "aplico_garantias", "numero_de_acto", "tipo_de_sancion",
        "descripcion_otro_tipo_de", "estado", "tipo", "numero_de_version", "fecha_carga",
    ),
    filters=(
        CONTRACT_ID,
        text("process_id", "id_proceso", "Process id"),
        number("provider_code", "as_codigo_proveedor_objeto", "SECOP code of the sanctioned "
               "provider"),
        text("sanction_type", "tipo_de_sancion", "Sanction type"),
        flag("applied_guarantees", "aplico_garantias", "Whether guarantees were applied"),
        *date_range("event", "fecha_evento", "Event date"),
        *date_range("updated", "fecha_carga", "Load date"),
    ),
    notes=("The provider's name is not selected; it is identified by its SECOP code.",),
)

SECOP_I_SANCTIONS = DatasetSpec(
    source_id="secop_i_sanctions",
    dataset_id="4n4q-k399",
    title="Multas y Sanciones SECOP I",
    provider=SECOP,
    modules=MVP,
    description="Historical SECOP I sanctions: dates, values and contract references.",
    fields=(
        "nombre_entidad", "nit_entidad", "nivel", "orden", "municipio", "numero_de_resolucion",
        "documento_contratista", "nombre_contratista", "numero_de_contrato", "valor_sancion",
        "fecha_de_publicacion", "fecha_de_firmeza", "fecha_de_cargue", "ruta_de_proceso",
    ),
    filters=(
        text("entity_nit", "nit_entidad", "NIT of the entity"),
        text("contract_number", "numero_de_contrato", "Contract number"),
        *date_range("published", "fecha_de_publicacion", "Publication date"),
        *date_range("updated", "fecha_de_cargue", "Load date"),
    ),
    redactions=(provider_identity("documento_contratista", "nombre_contratista"),),
)

SECOP_CONTRACT_EXECUTION = DatasetSpec(
    source_id="secop_contract_execution",
    dataset_id="mfmm-jqmq",
    title="SECOP II - Ejecución Contratos",
    provider=SECOP,
    modules=MVP,
    description="Contract execution: deliverables, expected/actual dates and progress "
    "percentages.",
    fields=(
        "identificadorcontrato", "tipoejecucion", "nombreplan", "fechadeentregaesperada",
        "porcentajedeavanceesperado", "fechadeentregareal", "porcentaje_de_avance_real",
        "estado_del_contrato", "referencia_de_articulos", "descripci_n", "unidad",
        "cantidad_adjudicada", "cantidad_planeada", "cantidadrecibida", "cantidadporrecibir",
        "fechacreacion",
    ),
    filters=(
        text("contract_id", "identificadorcontrato", "SECOP II contract id"),
        text("execution_type", "tipoejecucion", "Execution type"),
        *date_range("expected_delivery", "fechadeentregaesperada", "Expected delivery date"),
        *date_range("created", "fechacreacion", "Creation date"),
    ),
    notes=("The meaning of the progress percentages must be validated before modelling.",),
)

SECOP_GUARANTEES = DatasetSpec(
    source_id="secop_guarantees",
    dataset_id="gjp9-cutm",
    title="SECOP II - Garantias",
    provider=SECOP,
    modules=MVP,
    description="Contract guarantees: type, amount, validity and references.",
    fields=(
        "id_contrato", "aseguradora", "numeropoliza", "tipopoliza", "subtipopoliza", "ladopoliza",
        "estado", "valor", "fechadecreacionpoliza", "fechaenviopoliza", "fechafinpoliza",
        "fecha_de_creacion",
    ),
    filters=(
        CONTRACT_ID,
        text("insurer", "aseguradora", "Insurance company"),
        text("policy_type", "tipopoliza", "Policy type"),
        text("status", "estado", "Policy status"),
    ),
    notes=(
        "Date columns are published as text, so date filters are not offered.",
        "Insured party and beneficiary names are not selected.",
    ),
)

SECOP_INVOICES = DatasetSpec(
    source_id="secop_invoices",
    dataset_id="ibyt-yi2f",
    title="SECOP II - Facturas",
    provider=SECOP,
    modules=MVP,
    description="Invoices: values, dates, status and references.",
    fields=(
        "id_contrato", "id_pago", "numero_de_factura", "fecha_factura", "valor_neto",
        "valor_total", "valor_a_pagar", "fecha_de_entrega", "radicado", "fecha_estiamda_de_pago",
        "estado", "pago_confirmado", "codigo_entidad",
    ),
    filters=(
        CONTRACT_ID,
        text("status", "estado", "Invoice status"),
        number("entity_code", "codigo_entidad", "SECOP code of the entity"),
        flag("payment_confirmed", "pago_confirmado", "Whether the payment was confirmed"),
    ),
    notes=("Date columns are published as text, so date filters are not offered.",),
)

SECOP_PAYMENT_PLANS = DatasetSpec(
    source_id="secop_payment_plans",
    dataset_id="uymx-8p3j",
    title="SECOP II - Plan de pagos",
    provider=SECOP,
    modules=MVP,
    description="Scheduled and actual payments: dates and amounts.",
    fields=(
        "id_del_contrato", "referencia_contrato", "id_de_pago", "codigo_entidad", "nit_entidad",
        "nombre_entidad", "numero_de_factura", "estado", "fecha_de_emision",
        "fecha_de_recepcion", "fecha_de_vencimiento", "fecha_estimada_de_pago",
        "fecha_real_de_pago", "fecha_de_entrega_original", "fecha_inicio_contrato",
        "valor_neto_de_la_factura", "valor_total_de_la_factura", "valor_a_pagar", "valor_neto",
        "valor_total", "obligado_a_facturar_electr", "compromiso_presupuestal",
        "plan_de_recepci_n", "documento_proveedor", "nombre_proveedor",
    ),
    filters=(
        text("contract_id", "id_del_contrato", "SECOP II contract id"),
        text("status", "estado", "Payment status"),
        number("entity_code", "codigo_entidad", "SECOP code of the entity"),
        *date_range("issued", "fecha_de_emision", "Issue date"),
        *date_range("estimated_payment", "fecha_estimada_de_pago", "Estimated payment date"),
    ),
    redactions=(provider_identity("documento_proveedor", "nombre_proveedor"),),
)

SECOP_EXECUTION_LOCATIONS = DatasetSpec(
    source_id="secop_execution_locations",
    dataset_id="gra4-pcp2",
    title="SECOP II - Ubicaciones ejecucion contratos",
    provider=SECOP,
    modules=MVP,
    description="Geographic location where contracts are executed.",
    fields=(
        "id_contrato", "referencia_del_contrato", "proceso_de_compra", "nombre_entidad",
        "codigo_entidad", "nit_entidad", "ubicacion", "codigo_proveedor", "tipodocproveedor",
        "documento_proveedor", "proveedor_adjudicado", "urlproceso", "fecha_carga",
    ),
    filters=(
        CONTRACT_ID,
        text("process_id", "proceso_de_compra", "Procurement portfolio id"),
        number("entity_code", "codigo_entidad", "SECOP code of the entity"),
        *date_range("updated", "fecha_carga", "Load date"),
    ),
    redactions=(provider_identity("documento_proveedor", "proveedor_adjudicado"),),
    notes=("The document type never says NIT here, so only the NIT pattern is checked.",),
)

SECOP_PROCESS_BPIN = DatasetSpec(
    source_id="secop_process_bpin",
    dataset_id="d9na-abhe",
    title="SECOP II - BPIN por Proceso",
    provider=SECOP,
    modules=MVP,
    description="Link between procurement processes/contracts and public investment projects "
    "(BPIN).",
    fields=(
        "codigo_bpin", "anno_bpin", "id_proceso", "id_contracto", "id_portafolio",
        "validacion_bpin",
    ),
    filters=(
        text("bpin", "codigo_bpin", "BPIN project code"),
        number("bpin_year", "anno_bpin", "BPIN year"),
        text("process_id", "id_proceso", "Process id, e.g. CO1.REQ.123"),
        text("contract_id", "id_contracto", "SECOP II contract id"),
        text("portfolio_id", "id_portafolio", "Portfolio id"),
    ),
    notes=("Replaces 6sji-yk9b, which answers HTTP 403.",),
)


# --- Contractor profile (legal entities only) ----------------------------------------------------

_FINANCIAL_FIELDS = (
    "nit", "codigo_instancia", "numero_radicado", "id_punto_entrada", "punto_entrada",
    "id_taxonomia", "taxonomia", "fecha_corte", "periodo", "concepto", "valor",
)
_FINANCIAL_FILTERS = (
    number("nit", "nit", "NIT of the company (without verification digit)"),
    number("taxonomy_id", "id_taxonomia", "XBRL taxonomy id"),
    search("concept_contains", "concepto", "Text contained in the financial concept"),
    *date_range("cutoff", "fecha_corte", "Reporting cut-off date"),
)
_FINANCIAL_NOTES = (
    "Long format: one row per company, cut-off date, period and concept. Filter by NIT and "
    "cut-off date.",
    "Updated yearly (last update July 2026).",
)


def supersociedades_statement(source_id: str, dataset_id: str, title: str,
                              description: str) -> DatasetSpec:
    """Spec of a Supersociedades NIIF financial statement dataset (they share one schema)."""
    return DatasetSpec(
        source_id=source_id,
        dataset_id=dataset_id,
        title=title,
        provider=Provider.SUPERSOCIEDADES,
        modules=PROFILE,
        description=description,
        fields=_FINANCIAL_FIELDS,
        filters=_FINANCIAL_FILTERS,
        row_filters=(LegalEntityRowFilter("nit"),),
        notes=_FINANCIAL_NOTES,
    )


SUPERSOCIEDADES_FINANCIAL_POSITION = supersociedades_statement(
    "supersociedades_financial_position", "pfdp-zks5",
    "Estados Financieros NIIF- Estado de Situación Financiera",
    "Statement of financial position: assets, liabilities and equity.",
)
SUPERSOCIEDADES_INCOME_STATEMENT = supersociedades_statement(
    "supersociedades_income_statement", "prwj-nzxa",
    "Estados Financieros NIIF- Estado de Resultado Integral",
    "Statement of comprehensive income: revenue, profit and results.",
)
SUPERSOCIEDADES_COVER_SHEET = supersociedades_statement(
    "supersociedades_cover_sheet", "6hqw-m3dm",
    "Estados Financieros NIIF- Carátula",
    "Cover sheet: company identification and context of the financial reports.",
)

RUES_REGISTRATIONS = DatasetSpec(
    source_id="rues_registrations",
    dataset_id="c82u-588k",
    title="Personas Naturales, Personas Jurídicas y Entidades Sin Animo de Lucro",
    provider=Provider.RUES,
    modules=PROFILE,
    description="Commercial registry of legal entities: registration, economic activity, "
    "status and renewal.",
    fields=(
        "numero_identificacion", "digito_verificacion", "nit", "razon_social", "sigla",
        "codigo_camara",
        "camara_comercio", "matricula", "inscripcion_proponente", "codigo_clase_identificacion",
        "clase_identificacion", "cod_ciiu_act_econ_pri", "cod_ciiu_act_econ_sec", "ciiu3",
        "ciiu4", "fecha_matricula", "fecha_renovacion", "ultimo_ano_renovado", "fecha_vigencia",
        "fecha_cancelacion", "codigo_tipo_sociedad", "tipo_sociedad",
        "codigo_organizacion_juridica", "organizacion_juridica", "codigo_categoria_matricula",
        "categoria_matricula", "codigo_estado_matricula", "estado_matricula",
        "fecha_actualizacion",
    ),
    filters=(
        text("nit", "numero_identificacion", "NIT of the company (without verification digit)"),
        text("chamber_code", "codigo_camara", "Chamber of commerce code"),
        text("registration_status", "estado_matricula", "Registration status"),
        text("main_ciiu", "cod_ciiu_act_econ_pri", "Main CIIU economic activity code"),
    ),
    base_conditions=(
        Condition("clase_identificacion", Operator.EQ, ("NIT",)),
        Condition("organizacion_juridica", Operator.NE, ("PERSONA NATURAL",)),
    ),
    row_filters=(LegalEntityRowFilter("numero_identificacion"),),
    notes=(
        "The NIT of legal entities is published in 'numero_identificacion'; the 'nit' column is "
        "usually empty.",
        "The dataset mixes natural persons (about 74% of rows); they are excluded at the source.",
        "Names of natural persons and legal representatives are never selected.",
        "All columns are published as text, so date filters are not offered.",
    ),
)

SECOP_SUPPLIERS = DatasetSpec(
    source_id="secop_suppliers",
    dataset_id="qmzu-gj57",
    title="SECOP II - Proveedores Registrados",
    provider=SECOP,
    modules=PROFILE,
    description="Registered suppliers that are legal entities: identification, type, "
    "categories and status.",
    fields=(
        "codigo", "nit", "nombre", "es_entidad", "es_grupo", "esta_activa", "fecha_creacion",
        "codigo_categoria_principal", "descripcion_categoria_principal", "tipo_empresa",
        "espyme", "tama_o_entidad", "pais", "departamento", "municipio",
    ),
    filters=(
        text("supplier_code", "codigo", "SECOP supplier code"),
        text("nit", "nit", "NIT of the supplier"),
        text("company_type", "tipo_empresa", "Company type"),
        text("department", "departamento", "Department"),
        *date_range("created", "fecha_creacion", "Registration date"),
    ),
    base_conditions=(
        Condition(
            "tipo_empresa", Operator.NE, ("Persona Natural colombiana", "Persona Natural Extranjera")
        ),
    ),
    row_filters=(LegalEntityRowFilter("nit"),),
    notes=(
        "Contact data and legal representatives are never selected.",
        "The self-declared company type is unreliable (natural persons appear as 'Otro' or as "
        "companies); rows whose NIT is not a legal entity's are dropped.",
    ),
)


# --- Document metadata ---------------------------------------------------------------------------

_DOCUMENT_FIELDS = (
    "id_documento", "n_mero_de_contrato", "proceso", "nombre_archivo", "descripci_n",
    "extensi_n", "tamanno_archivo", "fecha_carga", "entidad", "nit_entidad",
    "url_descarga_documento",
)
_DOCUMENT_FILTERS = (
    number("document_id", "id_documento", "Document id"),
    text("contract_id", "n_mero_de_contrato", "SECOP II contract id"),
    text("process_id", "proceso", "Process/portfolio id, e.g. CO1.BDOS.123"),
    number("entity_nit", "nit_entidad", "NIT of the entity"),
    text("extension", "extensi_n", "File extension, e.g. pdf"),
    *date_range("uploaded", "fecha_carga", "Upload date"),
)


def document_references(period: str, dataset_id: str, title_suffix: str) -> DatasetSpec:
    """Spec of a yearly SECOP II document-reference dataset (they share one schema)."""
    return DatasetSpec(
        source_id=f"secop_document_references_{period}",
        dataset_id=dataset_id,
        title=f"SECOP II - Archivos Descarga Historico {title_suffix}",
        provider=SECOP,
        modules=DOCUMENTS,
        description=f"Metadata of documents uploaded to SECOP II ({title_suffix}).",
        fields=_DOCUMENT_FIELDS,
        filters=_DOCUMENT_FILTERS,
        notes=DOC_NOTE,
    )


DOCUMENT_REFERENCES = (
    document_references("2026", "dmgg-8hin", "2026"),
    document_references("2025", "h4m3-b4e2", "2025"),
    document_references("2024", "nbae-kzan", "2024"),
    document_references("2023", "3skv-9na7", "2023"),
    document_references("2022", "kgcd-kt7i", "2022"),
    document_references("until_2021", "f8va-cf4m", "Hasta 2021"),
)


# --- Procurement opportunities -------------------------------------------------------------------

_BID_FIELDS = (
    "identificador_de_la_oferta", "referencia_de_la_oferta", "id_del_proceso_de_compra",
    "referencia_del_proceso", "descripcion_del_procedimiento", "modalidad", "invitacion_directa",
    "entidad_compradora", "nit_entidad_compradora", "c_digo_entidad", "valor_de_la_oferta",
    "moneda", "fecha_de_registro", "c_digo_proveedor", "nit_del_proveedor", "nombre_proveedor",
)
_BID_FILTERS = (
    text("process_id", "id_del_proceso_de_compra", "Process id"),
    text("process_reference", "referencia_del_proceso", "Process reference"),
    number("entity_nit", "nit_entidad_compradora", "NIT of the buying entity"),
    text("provider_code", "c_digo_proveedor", "SECOP code of the bidder"),
    text("procurement_method", "modalidad", "Procurement modality"),
    *date_range("registered", "fecha_de_registro", "Bid registration date"),
)


def bids(period: str, dataset_id: str) -> DatasetSpec:
    """Spec of a SECOP II bids-per-process dataset (they share one schema)."""
    return DatasetSpec(
        source_id=f"secop_bids_{period}",
        dataset_id=dataset_id,
        title=f"SECOPII - Ofertas Por Proceso {period}",
        provider=SECOP,
        modules=OPPORTUNITIES,
        description=f"Bids registered per process ({period.replace('_', '-')}): participation "
        "and competition.",
        fields=_BID_FIELDS,
        filters=_BID_FILTERS,
        redactions=(provider_identity("nit_del_proveedor", "nombre_proveedor"),),
    )


SECOP_BIDS = (bids("2025_2026", "wi7w-2nvm"), bids("2023_2024", "b28v-edj8"))

SECOP_PROCESS_BIDDERS = DatasetSpec(
    source_id="secop_process_bidders",
    dataset_id="hgi6-6wh3",
    title="Proponentes por Proceso SECOP II",
    provider=SECOP,
    modules=OPPORTUNITIES,
    description="Providers registered as bidders in each process.",
    fields=(
        "id_procedimiento", "nombre_procedimiento", "fecha_publicaci_n", "nit_entidad",
        "codigo_entidad", "entidad_compradora", "codigo_proveedor", "nit_proveedor", "proveedor",
    ),
    filters=(
        text("process_id", "id_procedimiento", "Process id"),
        number("entity_code", "codigo_entidad", "SECOP code of the entity"),
        number("provider_code", "codigo_proveedor", "SECOP code of the bidder"),
        *date_range("published", "fecha_publicaci_n", "Publication date"),
    ),
    redactions=(provider_identity("nit_proveedor", "proveedor"),),
)

SECOP_SUPPLIER_GROUPS = DatasetSpec(
    source_id="secop_supplier_groups",
    dataset_id="ceth-n4bn",
    title="Grupos de Proveedores - SECOP II",
    provider=SECOP,
    modules=OPPORTUNITIES,
    description="Supplier groups (consortiums, temporary unions) and their members.",
    fields=(
        "codigo_grupo", "nit_grupo", "nombre_grupo", "tipo_empresa_grupo", "es_entidad",
        "es_proveedor", "esta_activo", "fecha_creaci_n_grupo",
        "codigo_categor_a_principal_grupo", "descripci_n_c_digo_categor_a_principal_grupo",
        "pais_grupo", "departamento_grupo", "minucipio", "es_mipyme", "codigo_participante",
        "nit_participante", "nombre_participante", "tipo_empresa_participante",
        "fecha_creaci_n_participante", "participacion", "es_lider_del_grupo",
    ),
    filters=(
        text("group_code", "codigo_grupo", "SECOP code of the group"),
        text("participant_code", "codigo_participante", "SECOP code of a member"),
        text("group_type", "tipo_empresa_grupo", "Group type, e.g. Consorcio"),
        *date_range("created", "fecha_creaci_n_grupo", "Group creation date"),
    ),
    redactions=(
        provider_identity("nit_grupo", "nombre_grupo"),
        provider_identity("nit_participante", "nombre_participante"),
    ),
    notes=("Contact data and legal representatives are never selected.",),
)

SECOP_PROCUREMENT_PLAN_ITEMS = DatasetSpec(
    source_id="secop_procurement_plan_items",
    dataset_id="9sue-ezhx",
    title="SECOPII - Plan Anual De Adquisiciones Detalle",
    provider=SECOP,
    modules=OPPORTUNITIES,
    description="Annual procurement plan items: future purchases, budgets, UNSPSC categories "
    "and expected dates.",
    fields=(
        "id", "identificador_unico", "id_plan_anual_de_adquisiciones", "id_paa_encabezado",
        "annio", "version_del_paa", "fecha_version", "descripcion", "categorias_unspsc",
        "modalidad", "tipo", "grupo_de_procedimiento", "causal_de_contratacion",
        "fecha_esperada_de_inicio", "fecha_esperada_de_recepcion", "duracion_esperada",
        "unidad_de_duracion_esperada", "origen_recursos", "valor_total_esperado",
        "valor_esperado_de_presupuesto", "se_requieren_vigencias_futuras",
        "estado_de_solicitud_de", "seleccion_abreviada_o_acuerdo", "procesos_relacionados",
        "url_proceso", "codigo_entidad", "nombre_entidad", "nit_entidad",
        "fecha_de_carga_del_paa",
    ),
    filters=(
        text("plan_id", "id_plan_anual_de_adquisiciones", "Procurement plan id"),
        text("entity_code", "codigo_entidad", "SECOP code of the entity"),
        text("entity_nit", "nit_entidad", "NIT of the entity"),
        number("year", "annio", "Plan year"),
        text("procurement_method", "modalidad", "Expected procurement modality"),
        search("category_contains", "categorias_unspsc", "UNSPSC code contained in categories"),
        search("description_contains", "descripcion", "Text contained in the description"),
        minimum("expected_value_min", "valor_total_esperado", "Minimum expected total value"),
        *date_range("updated", "fecha_de_carga_del_paa", "Plan load date"),
    ),
    notes=("Contact name, phone and email are never selected.",),
)

SECOP_PROCUREMENT_PLANS = DatasetSpec(
    source_id="secop_procurement_plans",
    dataset_id="b6m4-qgqv",
    title="SECOP II - PAA - Encabezado",
    provider=SECOP,
    modules=OPPORTUNITIES,
    description="Header of the annual procurement plans: institutional information and "
    "budgets.",
    fields=(
        "identificador_unico", "id_plan_anual_de_adquisiciones", "anno", "version", "estado",
        "codigo_entidad", "nombre_entidad", "departamento_paa", "municipio_paa", "mision_vision",
        "perspectiva_estrategica", "valor_presupuesto_general", "presupuesto_menor_cuantia",
        "presupuesto_minima_cuantia", "fecha_de_publicacion", "fecha_de_creacion",
        "fecha_de_ultima_modificacion", "identificador_requerimiento_compra",
    ),
    filters=(
        text("plan_id", "id_plan_anual_de_adquisiciones", "Procurement plan id"),
        number("year", "anno", "Plan year"),
        number("entity_code", "codigo_entidad", "SECOP code of the entity"),
        text("department", "departamento_paa", "Department"),
        *date_range("updated", "fecha_de_ultima_modificacion", "Last modification date"),
    ),
    notes=("Contact name, phone and email are never selected.",),
)

SECOP_BUDGET_COMMITMENTS = DatasetSpec(
    source_id="secop_budget_commitments",
    dataset_id="skc9-met7",
    title="SECOP II - Compromisos Presupuestales",
    provider=SECOP,
    modules=OPPORTUNITIES,
    description="Budget commitments linked to contracts.",
    fields=(
        "identificador_nico", "id_contrato", "referencia_contrato", "balance_compromiso",
        "balance_vigencia_futura", "estado_integraci_n", "fecha_interfase",
        "identificador_item", "tipo_de_compromiso", "c_digo_item", "valor_item",
        "fecha_registro_item", "estado_integraci_n_item", "valor_a_liberar",
    ),
    filters=(
        CONTRACT_ID,
        text("contract_reference", "referencia_contrato", "Contract reference"),
        number("commitment_type", "tipo_de_compromiso", "Commitment type code"),
    ),
)

SECOP_BUDGET_ITEMS = DatasetSpec(
    source_id="secop_budget_items",
    dataset_id="cwhv-7fnp",
    title="SECOP II - Rubros Presupuestales",
    provider=SECOP,
    modules=OPPORTUNITIES,
    description="Budget items (classification of the budget resources) per commitment.",
    fields=(
        "identificador_unico", "identificador_item_compromiso", "identificador_compromiso",
        "id_contrato", "referencia_contrato", "codigo", "nombre", "valor_actual", "anno",
    ),
    filters=(
        CONTRACT_ID,
        text("commitment_id", "identificador_compromiso", "Commitment id"),
        text("year", "anno", "Budget year"),
    ),
)


# --- Complementary reference data ----------------------------------------------------------------

DNP_INVESTMENT_PROJECTS = DatasetSpec(
    source_id="dnp_investment_projects",
    dataset_id="cf9k-55fw",
    title="DNP-proyectos_datos_basicos",
    provider=Provider.DNP,
    modules=REFERENCE,
    description="Public investment projects (BPIN): status, sector, responsible entity and "
    "financial totals.",
    fields=(
        "bpin", "nombreproyecto", "objetivogeneral", "estadoproyecto", "subestadoproyecto",
        "horizonte", "sector", "entidadresponsable", "codigoentidadresponsable",
        "programapresupuestal", "tipoproyecto", "plandesarrollonacional", "valortotalproyecto",
        "valorvigenteproyecto", "valorobligacionproyecto", "valorpagoproyecto",
        "totalbeneficiario",
    ),
    filters=(
        text("bpin", "bpin", "BPIN project code"),
        text("project_status", "estadoproyecto", "Project status"),
        text("sector", "sector", "Sector"),
        text("entity_code", "codigoentidadresponsable", "Responsible entity code"),
        search("name_contains", "nombreproyecto", "Text contained in the project name"),
    ),
    notes=(
        "Published by DNP on datos.gov.co; MapaInversiones has no documented public API.",
        "Physical progress is not available in this dataset.",
    ),
)

DNP_PROJECT_FINANCIAL_EXECUTION = DatasetSpec(
    source_id="dnp_project_financial_execution",
    dataset_id="v4ap-cvae",
    title="DNP-EjecucionFinancieraProy",
    provider=Provider.DNP,
    modules=REFERENCE,
    description="Financial execution of investment projects per BPIN, year and funding source.",
    fields=(
        "bpin", "nombre_del_proyecto", "sector", "vigencia", "horizonte", "fuentedefinanciaci_n",
        "tipoentidadfuentefinanciacion", "codigoentidadfuentefinanciacion",
        "entidadfuentefinanciacion", "tiporecursofuentefinanciacion", "entidadresponsable",
        "codigoentidadresponsable", "valorsolicitado", "valorinicial", "valorvigente",
        "valorcomprometido", "valorobligado", "valorpagado",
    ),
    filters=(
        text("bpin", "bpin", "BPIN project code"),
        text("year", "vigencia", "Budget year"),
        text("sector", "sector", "Sector"),
    ),
)

IDEAM_PRECIPITATION = DatasetSpec(
    source_id="ideam_precipitation",
    dataset_id="s54a-sgyg",
    title="Precipitación",
    provider=Provider.IDEAM,
    modules=REFERENCE,
    description="Precipitation observations per station and sensor.",
    fields=(
        "codigoestacion", "codigosensor", "fechaobservacion", "valorobservado", "unidadmedida",
        "descripcionsensor", "nombreestacion", "departamento", "municipio", "zonahidrografica",
        "latitud", "longitud",
    ),
    filters=(
        text("station_code", "codigoestacion", "IDEAM station code"),
        text("department", "departamento", "Department"),
        text("municipality", "municipio", "Municipality"),
        *date_range("observed", "fechaobservacion", "Observation time"),
    ),
    order_by=("fechaobservacion", ":id"),
    required_filters=("observed_from",),
    notes=(
        "Very large (about 1.4 million rows in two weeks). 'observed_from' is required and pages "
        "are ordered by observation time: ordering by :id with a date filter makes the provider "
        "time out (> 120 s), while the time order answers in seconds.",
        "Combine with station_code or municipality for the fastest answers; a department filter "
        "is slower (about 25 s per page).",
    ),
)

IDEAM_STATIONS = DatasetSpec(
    source_id="ideam_stations",
    dataset_id="hp9r-jxuu",
    title="Catálogo Nacional de Estaciones del IDEAM",
    provider=Provider.IDEAM,
    modules=REFERENCE,
    description="National catalog of IDEAM meteorological and hydrological stations.",
    fields=(
        "codigo", "nombre", "categoria", "tecnologia", "estado", "departamento", "municipio",
        "ubicaci_n", "altitud", "latitud", "longitud", "fecha_instalacion", "fecha_suspension",
        "area_operativa", "corriente", "area_hidrografica", "zona_hidrografica",
        "subzona_hidrografica", "entidad",
    ),
    filters=(
        text("station_code", "codigo", "Station code"),
        text("category", "categoria", "Station category"),
        text("status", "estado", "Station status"),
        text("department", "departamento", "Department"),
        text("municipality", "municipio", "Municipality"),
    ),
)

DIVIPOLA_MUNICIPALITIES = DatasetSpec(
    source_id="divipola_municipalities",
    dataset_id="gdxc-w37w",
    title="DIVIPOLA- Códigos municipios",
    provider=Provider.DANE,
    modules=REFERENCE,
    description="DANE codes of departments and municipalities.",
    fields=("cod_dpto", "dpto", "cod_mpio", "nom_mpio", "tipo_municipio", "longitud", "latitud"),
    filters=(
        text("department_code", "cod_dpto", "DANE department code"),
        text("municipality_code", "cod_mpio", "DANE municipality code"),
    ),
    notes=("Last updated January 2025.",),
)

DIVIPOLA_DEPARTMENTS = DatasetSpec(
    source_id="divipola_departments",
    dataset_id="vcjz-niiq",
    title="DIVIPOLA- Códigos departamentos",
    provider=Provider.DANE,
    modules=REFERENCE,
    description="DANE codes of departments.",
    fields=("codigo_departamento", "nombre_departamento", "longitud", "latitud"),
    filters=(text("department_code", "codigo_departamento", "DANE department code"),),
    notes=("Coordinates use a decimal comma. Last updated January 2025.",),
)


# --- Registry ------------------------------------------------------------------------------------

CATALOG: tuple[DatasetSpec, ...] = (
    SECOP_CONTRACTS,
    SECOP_CONTRACT_MODIFICATIONS,
    SECOP_CONTRACT_SUSPENSIONS,
    SECOP_CONTRACT_ADDITIONS,
    SECOP_PROCESSES,
    SECOP_SANCTIONS,
    SECOP_I_SANCTIONS,
    SECOP_CONTRACT_EXECUTION,
    SECOP_GUARANTEES,
    SECOP_INVOICES,
    SECOP_PAYMENT_PLANS,
    SECOP_EXECUTION_LOCATIONS,
    SECOP_PROCESS_BPIN,
    SUPERSOCIEDADES_FINANCIAL_POSITION,
    SUPERSOCIEDADES_INCOME_STATEMENT,
    SUPERSOCIEDADES_COVER_SHEET,
    RUES_REGISTRATIONS,
    SECOP_SUPPLIERS,
    *DOCUMENT_REFERENCES,
    *SECOP_BIDS,
    SECOP_PROCESS_BIDDERS,
    SECOP_SUPPLIER_GROUPS,
    SECOP_PROCUREMENT_PLAN_ITEMS,
    SECOP_PROCUREMENT_PLANS,
    SECOP_BUDGET_COMMITMENTS,
    SECOP_BUDGET_ITEMS,
    DNP_INVESTMENT_PROJECTS,
    DNP_PROJECT_FINANCIAL_EXECUTION,
    IDEAM_PRECIPITATION,
    IDEAM_STATIONS,
    DIVIPOLA_MUNICIPALITIES,
    DIVIPOLA_DEPARTMENTS,
)

EXCLUDED_DATASETS: tuple[ExcludedDataset, ...] = (
    ExcludedDataset(
        dataset_id="6sji-yk9b",
        title="SECOP II - BPIN por proceso (old id)",
        reason="Metadata and rows answer HTTP 403 Forbidden (verified 2026-12-17).",
        replacement="d9na-abhe",
    ),
    ExcludedDataset(
        dataset_id="e2u2-swiw",
        title="SECOP II - Modificaciones a Procesos",
        reason="Not updated since 2021-02-15; it cannot provide recent process changes.",
        replacement="p6dx-8zbt (fecha_de_ultima_publicaci)",
    ),
)
