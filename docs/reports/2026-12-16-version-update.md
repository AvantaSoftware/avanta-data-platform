# Report — Version update and standardisation

**Project:** Avanta Data Platform · **Phase:** zero (local environment) · **Date:** 2026-12-16
**Status:** completed, except the Docker Desktop (Engine/Compose) update, which the team decided
to leave for last (§9).

Every version in this report was taken from the running containers and the installed Python
environments, not only from the configuration files.

---

## 1. Versions before and after

### Changed

| Component | Before | After | Verified in |
|---|---|---|---|
| Local Python | 3.12.15 | **3.12.16** | `.venv` (`uv run python`) |
| Local uv | 0.13.1 | **0.13.14** | `uv --version` |
| uv in the Airflow image | 0.13.13 (base image) | **0.13.14** | package binary and metadata in the container |
| uv to build Data Serving | 0.13.1 | **0.13.14** | `uv` stage of the Dockerfile (not left in the final image) |
| Object storage | pgsty/minio RELEASE.2026-08-04 | **pgsty/silo RELEASE.2026-12-16T00-00-00Z** | `silo --version` (commit 863e1f307ed2, Go 1.27.5) |
| Storage client | pgsty/mc RELEASE.2026-12-07 | **pgsty/mc RELEASE.2026-12-16T00-00-00Z** | `mc --version` |
| Fluent Bit | 5.2.1 | **5.2.2** | `fluent-bit --version` |
| Docker Engine | 29.8.2 | 29.8.2 — **pending** (§9) | `docker version` |
| Docker Compose | 5.6.0 | 5.6.0 — **pending** (§9) | `docker compose version` |

### Kept (checked at runtime)

| Group | Versions |
|---|---|
| Language (images) | Python 3.12.16 |
| Orchestration | Airflow 3.4.1 (latest stable, released 2026-12-11) · Task SDK 1.4.1 · providers celery 4.0.1, postgres 7.1.2, amazon 9.42.0, standard 1.22.1 · Celery 5.6.3 · Kombu 5.6.2 · amqp 5.4.2 |
| Infrastructure | PostgreSQL 17.12 · RabbitMQ 4.4.2 · Erlang/OTP 29 |
| Libraries | Polars 2.2.0 · SQLAlchemy 2.0.59 · psycopg 3.3.9 · psycopg2-binary 2.9.13 · Alembic 1.20.1 · boto3 1.43.117 · httpx 0.28.1 · Pydantic 2.14.4 · pydantic-settings 2.16.4 · structlog 26.1.0 · FastAPI 0.165.2 · Uvicorn 0.55.0 · pytest 9.2.0 |

`psycopg2-binary` is kept because Airflow uses it for its metadata database (the
`postgresql+psycopg2` connection). Avanta's own code uses only psycopg 3.

## 2. Rationale for each change

- **Python 3.12.16:** aligns the local environment with the images. `.python-version` pins the
  exact patch.
- **uv 0.13.14:**
  - `pyproject.toml` requires `required-version = ">=0.13.14,<0.14"`, so older versions refuse
    to operate on the project.
  - The official Airflow 3.4.1 constraints pin exactly `uv==0.13.14`. The base image was
    published with 0.13.13, before that update.
  - In the Airflow image, uv is installed as a package of the `airflow` group with a verified
    hash, so binary and metadata match. That way the binary of the official distribution is not
    overwritten by hand.
  - The build uses the digest-pinned 0.13.14 binary, mounted only during the install step.
- **SILO:** `pgsty/minio` was renamed `pgsty/silo` on 2026-08-06 and the old repository no longer
  receives releases (it does not redirect). 2026-08-04 was the last MinIO-branded release.
  Decision details in [ADR-0011](../decisions/ADR-0011-migration-to-pgsty-silo.md).
- **mc 2026-12-16:** the client paired with SILO 2026-12-16 in the official component matrix.
- **Fluent Bit 5.2.2:** patch release of the same minor. The configuration needed no changes.
- **Digests on every image:** every external reference in `compose.yaml` and in the Dockerfiles
  carries `tag@sha256:` (multi-platform index). The tag documents the version; the digest
  guarantees the same bytes on every build. There is no `latest`.
- **`--locked` instead of `--frozen` in the builds:** the build fails if `uv.lock` does not
  match `pyproject.toml`.

## 3. Files modified and created

| File | Change |
|---|---|
| `.python-version` | `3.12` → `3.12.16` |
| `pyproject.toml` | `required-version >=0.13.14,<0.14`; `uv_build >=0.13.14,<0.14`; `uv==0.13.14` in the `airflow` group; constraints block regenerated (185 packages) |
| `uv.lock` | Regenerated: 192 packages (+`uv`); no other version changed |
| `compose.yaml` | New SILO, mc and Fluent Bit; digests on every image; native healthcheck `silo healthcheck ready` |
| `infrastructure/docker/airflow.Dockerfile` | Base by digest; build-time uv 0.13.14 by digest; `--locked` |
| `infrastructure/docker/serving.Dockerfile` | `python:3.12.16-slim-trixie` and uv 0.13.14 by digest; `--locked` |
| `scripts/s3_inventory.py` | **New.** Read-only inventory (buckets, versioning, lock, every version with its SHA-256) to compare before and after storage changes |
| `tests/test_repository.py` | **New.** Secrets, forbidden packages, pinned versions, digests and constraints drift |
| `tests/infrastructure/*.py` | **New.** 7 files: storage, PostgreSQL, RabbitMQ, Airflow/Celery, logs, Data Serving and fixtures |
| `docs/decisions/ADR-0011-migration-to-pgsty-silo.md` | **New** |
| `backups/2026-12-16-silo-migration/` | **New.** Backups, inventories, states and Trivy results (ignored by git) |

No file, volume, database, bucket or object was deleted.

## 4. Image digests

| Image | Digest (index) |
|---|---|
| `apache/airflow:slim-3.4.1-python3.12` | `sha256:905da62be50f8121ff4ee61efd567bf196ac575dd86f5fce487fdb53ef06f4f8` |
| `python:3.12.16-slim-trixie` | `sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016` |
| `ghcr.io/astral-sh/uv:0.13.14` | `sha256:c27ad011934a5ce853963fef628d402706dac38f6621bf9ccdae416e8fb225e8` |
| `postgres:17.12-alpine` | `sha256:af0fdbc877fc571fd90e131fc083cd84b6ab35e2123a34192592c016cffb8428` |
| `rabbitmq:4.4.2-management-alpine` | `sha256:edcee80e7b2a6c010fcd8b243e3b70b92fa1f2785abcaac73d54cee3f2028d3b` |
| `pgsty/silo:RELEASE.2026-12-16T00-00-00Z` | `sha256:e4c99e238f95c277084ff4ea3d1767cda5cd53739d1405d86f5bb6cfa5022d8f` |
| `pgsty/mc:RELEASE.2026-12-16T00-00-00Z` | `sha256:6dbd022bd3c11bad8242646240b8fcd28f6facc1121b3616f6d0a49771f05080` |
| `fluent/fluent-bit:5.2.2` | `sha256:eea52a2acac36efb36a1c19b14adce3b739ac2fe75aaa1a2cb6947a314db4caa` |
| `aquasec/trivy:0.77.0` (scan only) | `sha256:6c905f47039ccead7e05e9c452b9a880e02d5a410d7eb6b70fa71fd9f7f54a36` |
| `avanta/airflow:3.4.1-avanta-0.2.0` (built) | ID `sha256:8c5e600869fffa8b22cb3ffd0e3a166872b12a0a4271bb5e399538d20f479a07` |
| `avanta/data-serving:0.2.0` (built) | ID `sha256:2ab5a44247d2d738a129bb61acf00d931b4f950757f4dc8488acac5320f61757` |

**Provenance:**
- Every image comes from its official publisher on Docker Hub, except uv, which comes from GHCR
  (Astral).
- All of them publish build attestations, except Fluent Bit 5.2.2, which does not.
- SILO also publishes an SPDX SBOM and manifests signed with Sigstore.

## 5. Image sizes

| Image | Before | After |
|---|---|---|
| avanta/airflow | 1.76 GB | 1.82 GB (official slim base: 1.34 GB) |
| avanta/data-serving | 310 MB | 311 MB |
| Storage (minio → silo) | 216 MB | 245 MB (includes `mcli` and the embedded console v2.8.5) |
| mc | 78.3 MB | 78.7 MB |
| fluent-bit | 184 MB | 185 MB |
| postgres / rabbitmq | 439 MB / 292 MB | unchanged |

The extra 60 MB in Airflow come from the uv package update: the 0.13.13 package of the base image
stays in a lower layer. The image still has no pandas, pyarrow, Dask, Ruff or build tools.

**Idle usage** (`docker stats`, 10 containers with Data Serving): ≈ 2.1 GiB of RAM in total and
< 10 % CPU. Every service stays below its limits.

## 6. Vulnerabilities (Trivy 0.77.0, vulnerabilities only, local images)

| Image | Critical | High | Fixable | Source of the fixable ones |
|---|---|---|---|---|
| rabbitmq 4.4.2 | 0 | 0 | — | — |
| mc 2026-12-16 | 0 | 0 | — | — |
| silo 2026-12-16 | 0 | 1 | 0 | — |
| fluent-bit 5.2.2 | 0 | 7 | 0 | — |
| data-serving | 0 | 60 | 11 | Debian: openssl/libssl3, libc6, libzstd1, passwd |
| postgres 17.12 | 1 | 30 | 31 | `gosu` binary built with Go 1.24.6 |
| airflow | 4 | 133 | 18 | Debian (`linux-libc-dev`, `passwd`) and an old copy of `setuptools` 70.3.0 (the active one is 84.2.1) |

**Assessment:**
- **postgres:** the 31 fixable ones are in `gosu`, which only switches user at startup and does
  not keep running. They will be resolved by the next official rebuild.
- **airflow:**
  - The fixable critical one is `linux-libc-dev`, build headers unused at runtime.
  - The rest of the fixable ones are in account-management packages or in the inactive
    setuptools copy.
  - The official image is not modified; the next 3.4.x release is awaited.
- **data-serving:** the only case with runtime fixes already published (openssl, glibc).
  Options:
  - **Recommended:** pin the next `python:3.12.16-slim-trixie` digest once it includes them.
    Keeps reproducibility.
  - Add `apt-get upgrade` to the final stage: fixes now, but the build stops being reproducible
    byte for byte.
- **No service is exposed outside 127.0.0.1.**

**Python dependencies:**
- `uv pip check` locally, in the Airflow image and in the Data Serving build: compatible.
- The Airflow image contains exactly the `uv.lock` versions. Only `colorama` (Windows only) and
  `httpx2-jsfetch` (Emscripten only) are missing.
- The `redis` 6.4.0 client library arrives transitively: `apache-airflow-providers-celery`
  declares `celery[redis]`. There is no Redis server and it is not used.
- The full JSON results are in `backups/2026-12-16-silo-migration/trivy/` (local only).

## 7. Tests — actual results

Suite: `uv run --locked --all-extras pytest`. **63 tests passed, 0 failed, 0 skipped** against the
stack already migrated to SILO.

| Requested check | Result | How it was verified |
|---|---|---|
| Every container starts | ✅ | `docker compose up -d --wait`; the 4 init services exit with 0; 0 restarts |
| Healthchecks | ✅ | All `healthy`. Fluent Bit has no container healthcheck (risk §11) |
| Connectivity between services | ✅ | End-to-end run: API → scheduler → RabbitMQ → workers → PostgreSQL → SILO |
| PostgreSQL persistence | ✅ | Container recreated: OIDs of the 5 databases, `dag_run` and Alembic revision identical |
| Buckets: existence and integrity | ✅ | 10 buckets with the expected versioning/lock; 78/78 previous objects with the same version_id, size and SHA-256 |
| S3 read and write | ✅ | Per service account, with allowed and denied cases |
| Parquet read and write | ✅ | Polars `write_parquet`, `read_parquet` and `scan_parquet` with a filter, directly on `s3://silver` |
| CeleryExecutor | ✅ | DAG `infra_smoke_celery_queues` in `success` state |
| Distribution through RabbitMQ | ✅ | Queues `etl` and `documents` with consumers; each task on its queue |
| Tests on both workers | ✅ | Task `hostname`: `worker-etl…` and `worker-documents…` |
| Airflow remote logs | ✅ | One file per task in `logs/airflow/dag_id=…/run_id=…/` |
| Fluent Bit shipping | ✅ | Recent `.jsonl.gz` batches from the 6 core services |
| Recovery after outages | ✅ | Two real MinIO/SILO outages (12 s, and the migration one): records produced during the outage were delivered afterwards |
| Data Serving read-only | ✅ | PostgreSQL rejects CREATE and INSERT even with `SET default_transaction_read_only = off`; no access to other databases; S3 limited to gold and `documents/redactados`; `/health/ready` 200 |
| `uv pip check` | ✅ | Local (46 packages) and in the Airflow image (188) |
| `uv sync --locked` | ✅ | `.venv` recreated from scratch with Python 3.12.16 |
| No dependency conflicts | ✅ | 185 packages shared with the Airflow constraints, 0 differences |
| Polars × Celery | ✅ | Per worker: concurrency 2 × 1 Polars thread = 2 threads = the 2.0 CPU limit. The container sees 6 CPUs: without `POLARS_MAX_THREADS` there would be 12 threads on 2 CPUs |

**SILO compatibility** (item 10 of the request), checked first on a cloned, isolated volume and
repeated afterwards on the real data:
- boto3 with SigV4: ✅
- SHA-256 checksums (a wrong checksum is rejected): ✅
- Presigned URLs (a tampered signature returns 403): ✅
- Object Lock in GOVERNANCE mode (blocks deletion unless explicitly bypassed): ✅
- IAM policies with strict JSON decoding: `minio-init` run twice, idempotent: ✅
- Polars with Parquet: ✅
- Airflow remote logs: ✅
- Fluent Bit: ✅

## 8. Compatibility issues found

| Issue | Resolution |
|---|---|
| SILO answers `InvalidRequest` ("WORM protected") instead of AWS's `AccessDenied` when deleting a locked version | Correct behaviour. The test accepts both codes |
| SILO adds the built-in `consolereadonly` policy | Informational; it does not affect the accounts |
| A boto3 client without `signature_version` produced SigV2 presigned URLs | The platform client already forces `s3v4`. The tests now use the same client factory |
| `.env` with end-of-line comments: `docker run --env-file` includes them in the value | Always use `docker compose`. The project scripts apply the same rule as Compose |
| The `mc` image has no `awk` or `sed` | The inventory is done in Python with boto3 |
| Docker Scout requires a Docker Hub login | Trivy was used instead, without credentials |

## 9. Pending: Docker Engine 29.10.2 and Compose 5.8.1

- The machine has **Docker Desktop 4.95.0** (Engine 29.8.2, Compose 5.6.0).
- Engine 29.10.2 ships with **Docker Desktop 4.103.0**, which also brings a Compose version
  ≥ 5.8.1. Check the exact number after installing.
- The official procedure on Windows is to update Docker Desktop:
  - from the UI: *Settings → Software updates*;
  - or, in an administrator terminal: `winget upgrade Docker.DockerDesktop`.
- The update requires administrator permissions and restarts the Docker engine. It does not touch
  the volumes.

**After updating:**
```bash
docker version --format '{{.Server.Version}}'   # expected 29.10.2
docker compose version --short                  # expected ≥ 5.8.1
docker compose up -d --wait
uv run --locked --all-extras pytest
```

## 10. Preserved configuration

- **Volumes:** `postgres-data`, `minio-data`, `rabbitmq-data`, `airflow-logs`, `airflow-auth`
  and `fluent-bit-buffer`, not recreated.
- **Storage service:** keeps the `minio` name, port 9000, the `MINIO_*` variables, the accounts,
  the policies and the buckets, including the legacy `artifacts` and `avanta_product`, pending a
  decision.
- **Unchanged:** the Airflow, Celery, RabbitMQ, Fluent Bit and PostgreSQL configuration, the
  resource limits and the exclusive binding to 127.0.0.1.

## 11. Outstanding risks

1. **SILO rollback to MinIO 2026-08-04:**
   - SILO may update metadata in `.minio.sys` that an older version might not accept.
   - That is why the safe rollback is to **restore the volume** from the cold backup, not just
     change the image (§12).
2. **Fluent Bit without a container healthcheck:** the image is distroless and has no curl. Its
   state is monitored through the arrival of recent batches (test
   `test_logs_are_recent_and_structured`).
3. **Fixable Debian vulnerabilities (data-serving):** waiting for the next base image digest
   (§6).
4. **Legacy credentials not rotated:** the PostgreSQL superuser and RabbitMQ administrator
   passwords are still those of the previous environment.
5. **Fluent Bit 5.2.2 publishes no provenance attestations;** its verification relies only on
   the digest.

## 12. Rollback procedure

The backups are in `backups/2026-12-16-silo-migration/` (on the local machine only, never in the
repository); verify them first with `sha256sum -c SHA256SUMS`:

| File | Content |
|---|---|
| `minio-data-precutover.tar.gz` | Cold backup right before the migration |
| `minio-data.tar.gz` | Earlier cold backup |
| `postgres-dumpall.sql.gz` | Logical PostgreSQL dump (contains password hashes) |
| `rabbitmq-definitions.json.gz` | RabbitMQ definitions |
| `rollback-images.txt` | Digests of the previous images |
| `inventory-before.txt` / `inventory-after.txt` / `iam-before.txt` | Inventories for comparison |

**Storage (SILO → MinIO 2026-08-04):**
1. Copy out the logs written after the migration, if they should be kept (for example with
   `mc mirror local/logs`).
2. `docker compose stop` (without `-v`).
3. In `compose.yaml`, restore the previous images:
   - `pgsty/minio:RELEASE.2026-08-04T00-00-00Z@sha256:b6bfe7239bfc83fb90d31612d9704d86039dd714f7904b3f1ad68f211e602372`
   - `pgsty/mc:RELEASE.2026-12-07T07-00-00Z@sha256:a06865b0188e26e91e710f38ade6025c71de209a90035607822f1518f949e6b9`
   - `fluent/fluent-bit:5.2.1@sha256:8db4e4fc1009fd6dabac7e6a3366ad006ca0c3a140ea938db79044d52964943d`

   And the previous healthcheck:
   `["CMD", "curl", "--fail", "--silent", "--max-time", "4", "http://localhost:9000/minio/health/live"]`.
4. Restore the volume from `minio-data-precutover.tar.gz`: empty `avanta_minio-data` and extract
   the tar with an `alpine` container, the same way the backup was created. **Never run two
   servers on the same volume.**
5. `docker compose up -d --wait`.
6. Check with `uv run python scripts/s3_inventory.py`, comparing against `inventory-before.txt`,
   and with `uv run --locked --all-extras pytest`.

**Python and uv:**
1. Restore `.python-version` (3.12.15).
2. In `pyproject.toml`: `required-version`, `uv_build`, and remove `uv==0.13.14` from the
   `airflow` group.
3. `python scripts/sync_airflow_constraints.py && uv lock && uv sync --locked --all-extras`.

**Images:**
1. Revert the Dockerfiles.
2. `docker compose build`.
3. `docker compose up -d --wait`.

PostgreSQL and RabbitMQ did not change version: they need no data rollback. If needed, the dump
and the definitions are available.
