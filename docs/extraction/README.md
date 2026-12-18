# Extraction layer (pipeline stage 1)

Package `avanta_data.extraction`. It reads raw records from the authorised external sources and
returns them without storing or transforming them. It does not use PostgreSQL or MinIO and is
independent of Data Serving.

**Out of scope at this stage:** persistence, business transformation, data models, migrations,
DAGs, workers, PDF download, AI and backend integration.

## Running

```bash
uv sync --locked --all-extras
uv run --locked --all-extras python -m avanta_data.extraction   # http://127.0.0.1:8010/docs
```

No service or container was added. The `extraction` extra (FastAPI, Uvicorn, HTTPX) reuses versions
already pinned in `uv.lock`.

Direct use from Airflow or Celery, without HTTP:

```python
from avanta_data.extraction.catalog import get_source
from avanta_data.extraction.runtime import extraction_session

async with extraction_session() as extractor:
    spec = get_source("secop_contracts")
    async for record in extractor.iter_records(spec, {"contract_type": ["Obra"]}):
        ...
```

## Architecture

Clean architecture: dependencies point inwards only, and
`tests/extraction/test_extraction_architecture.py` enforces the rule on the source code.

```
src/avanta_data/extraction/
  domain/          entities and policy, standard library only
                   query.py (Condition, SourceQuery), records.py, specs.py (DatasetSpec and its
                   invariants), privacy.py, errors.py (no HTTP knowledge)
  application/     ports.py (RecordSource), extractor.py (DatasetExtractor use cases),
                   filters.py, pagination.py (cursor), results.py
  catalog/         sources.py: the 38 specs and the excluded datasets, pure domain data
  infrastructure/  http.py: shared HTTPX pool, concurrency semaphore and retries
                   socrata/: soql.py (domain query -> SoQL) and client.py (RecordSource adapter)
  api/             FastAPI interface: app.py, routers/, schemas.py, errors.py (domain error ->
                   HTTP status, problem+json)
  config.py        SOCRATA_* and EXTRACTION_* settings (all with defaults)
  runtime.py       composition root: extraction_session() wires config, adapters and use cases
```

| Layer | May import |
|---|---|
| `domain` | nothing from the platform; no frameworks |
| `application` | `domain` |
| `catalog` | `domain` |
| `infrastructure` | `domain` |
| `api` | `domain`, `application`, `catalog`, `config`, `runtime` |

- **A single extractor** (`DatasetExtractor`) serves every source. What is specific to a dataset
  (fields, filters, mandatory conditions, order, privacy) is declared in its `DatasetSpec`, which
  validates its own consistency when it is built. Sources shared by the MVP and Opportunities
  (`secop_contracts`, `secop_processes`) have a single spec.
- **Provider-neutral use cases:** the extractor builds a domain `SourceQuery` and reads it through
  the `RecordSource` port. Only `infrastructure/socrata/soql.py` writes SoQL, so another provider
  only needs a new adapter.
- **SODA 2.1** (`/resource/{id}.json`). SODA 3 requires an app token (verified: HTTP 403 without
  one).
- **Concurrency:** async with a semaphore (`SOCRATA_MAX_CONCURRENCY`, default 4) and a shared
  keep-alive connection pool.
- **Retries:** GET only, on timeouts, transport errors, 429 and 5xx. Exponential backoff with
  jitter, honours `Retry-After`, `SOCRATA_MAX_ATTEMPTS` attempts (default 4).
- **Pagination:** offset + limit in a total order (`:id` by default). The cursor is opaque, bound to
  the filters, and flags (`consistency_warning`) when the dataset changed during pagination. The
  NDJSON export reads one page ahead and uses constant memory.
- **Validation:** typed, escaped filters (never raw SoQL); the provider answer is validated (a JSON
  array of objects). A catalog field the source no longer publishes raises `SchemaDriftError`.

## Endpoints

| Method and path | Purpose |
|---|---|
| `GET /health` | Process liveness |
| `GET /v1/sources?module=` | Catalog and excluded datasets |
| `GET /v1/sources/availability?module=` | Concurrent one-row probe per source |
| `GET /v1/sources/{source_id}` | Fields, filters, privacy rules, limitations and live metadata |
| `GET /v1/sources/{source_id}/schema-check` | Catalog fields vs provider columns |
| `GET /v1/sources/{source_id}/records?filter=&limit=&cursor=` | One page |
| `GET /v1/sources/{source_id}/records/export?filter=&max_records=&page_size=` | Full result as NDJSON |

Filters: `filter=name:value`, repeatable (AND across different filters, IN for the same filter).
Example: `/v1/sources/secop_contracts/records?filter=contract_type:Obra&filter=signed_from:2026-01-01`.
Errors follow RFC 9457 (`application/problem+json`): 422 invalid request, 502 the provider rejected
the query or changed its schema, 503 unavailable or rate limited (with `Retry-After`), 504 timeout.

## Verified catalog (2026-12-17)

All 38 sources passed the contract test against datos.gov.co: dataset reachable, every field
present and one page extracted.

| Module | Sources |
|---|---|
| `mvp` | `jbjy-vk9h` contracts · `u8cx-r425` modifications · `u99c-7mfm` suspensions · `cb9c-h8sn` additions · `p6dx-8zbt` processes · `it5q-hg94` sanctions II · `4n4q-k399` sanctions I · `mfmm-jqmq` execution · `gjp9-cutm` guarantees · `ibyt-yi2f` invoices · `uymx-8p3j` payment plan · `gra4-pcp2` locations · `d9na-abhe` BPIN per process |
| `contractor_profile` | `pfdp-zks5` · `prwj-nzxa` · `6hqw-m3dm` (Supersociedades) · `c82u-588k` RUES · `qmzu-gj57` suppliers |
| `documents` | `dmgg-8hin` 2026 · `h4m3-b4e2` 2025 · `nbae-kzan` 2024 · `3skv-9na7` 2023 · `kgcd-kt7i` 2022 · `f8va-cf4m` up to 2021 |
| `opportunities` | `wi7w-2nvm` · `b28v-edj8` bids · `hgi6-6wh3` bidders · `ceth-n4bn` groups · `9sue-ezhx` procurement plan detail · `b6m4-qgqv` procurement plan header · `skc9-met7` commitments · `cwhv-7fnp` budget items (plus the shared `jbjy-vk9h`, `p6dx-8zbt`) |
| `reference` | `cf9k-55fw` · `v4ap-cvae` (DNP) · `s54a-sgyg` precipitation · `hp9r-jxuu` stations (IDEAM) · `gdxc-w37w` · `vcjz-niiq` (DIVIPOLA) |

**Excluded:** `6sji-yk9b` (HTTP 403; replaced by `d9na-abhe`) and `e2u2-swiw` (not updated since
2021-02-15; recent changes come from `fecha_de_ultima_publicaci` in `p6dx-8zbt`).

**Pending, no open API:** CPI (DANE/BanRep, XLSX), UNSPSC (CCE Excel) and the Comptroller's
unfinished works. MapaInversiones has no documented API; the DNP SODA datasets are used instead and
do not include physical progress.

## Privacy

1. **Field allowlist applied at the source (`$select`):** contact data, legal representatives,
   supervisors, spending officers, bank accounts, user names and free-text notes are never
   requested.
2. **Identity redaction:** the supplier or contractor name and document are returned as `null`
   unless the identifier is a legal-entity NIT (9 digits starting with 8 or 9, with or without the
   check digit) and, when the field exists, the document type is `NIT`. Citizen ID numbers are
   therefore never returned. `codigo_proveedor`, SECOP's internal code, is kept as a join key.
3. **Legal-entity profiles only:** RUES and Suppliers exclude natural persons at the source, and
   the five profile sources also drop, row by row, identifiers that are not legal-entity NITs.
4. Logs record only counts and timings, never record contents.

## Known limitations

- Processes (`p6dx-8zbt`): no structured lots or items (only `numero_de_lotes`) and no structured
  requirements. Document references are joined by process id.
- Documents: there is no document-type field. File names and descriptions are free text that may
  mention people.
- Guarantees, Invoices and RUES publish dates as text: no date filters are offered.
- IDEAM precipitation requires `observed_from` and is paged by `fechaobservacion, :id`. Ordering by
  `:id` with a date filter exceeds 120 s at the provider.
- An unfiltered total count exceeds 60 s on large datasets, so responses do not include a total.
- NIT heuristic: some older legal entities with an 8-digit NIT are dropped as a precaution, because
  they cannot be told apart from a citizen ID.

## Tests

```bash
uv run --locked --all-extras pytest tests/extraction                                   # offline
EXTRACTION_LIVE_TESTS=1 uv run --locked --all-extras pytest tests/extraction -m live   # against datos.gov.co
```
