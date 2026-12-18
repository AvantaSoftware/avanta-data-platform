# Avanta Data Engineering Platform

Local foundation of the Avanta data platform (phase zero): infrastructure, configuration and
tests. It does **not** contain business logic, production DAGs, ETL pipelines, business endpoints
or artificial intelligence yet.

## Components

| Service | Technology | Role |
|---|---|---|
| `postgres` | PostgreSQL 17.12 | Databases `avanta_analytics` (schemas `business`, `metadata`, `pipeline`), `avanta_core` (empty) and `airflow_metadata` |
| `minio` | PGSTY SILO 2026-12-16 (S3) | Buckets `bronze`, `staging`, `silver`, `gold`, `documents`, `history`, `logs`, `audit`, `manifests`, `quarantine` |
| `rabbitmq` | RabbitMQ 4.4.2 | Celery broker (vhost `avanta`) |
| `airflow-*` | Airflow 3.4.1 + CeleryExecutor | API server, scheduler, DAG processor and two workers: queues `etl` and `documents` |
| `fluent-bit` | Fluent Bit 5.2.2 | Ships the container logs to `logs/services/` |
| `data-serving` | FastAPI (`serving` profile) | Read API; for now only `/health` and `/health/ready` |

Extraction layer (`avanta_data.extraction`, no container of its own): local FastAPI API that extracts
the SODA sources of datos.gov.co. See [`docs/extraction/README.md`](docs/extraction/README.md).

Python 3.12.16 · uv 0.13.14 · Polars 2.2.0 · SQLAlchemy 2.0 (Core) · psycopg 3. Every image is
pinned by digest. Detailed versions and decisions in
[`docs/reports/2026-12-16-version-update.md`](docs/reports/2026-12-16-version-update.md).

Every port is published on `127.0.0.1` only.

## Requirements

- Docker Desktop with Docker Compose v2 (assign at least 6 CPUs and 7 GB of RAM to the Docker VM).
- [uv](https://docs.astral.sh/uv/) ≥ 0.13.14, < 0.14. uv installs Python 3.12.16 automatically.

## Getting started

```bash
# 1. Generate .env with random secrets from .env.example (never overwrites an existing one)
python scripts/init_env.py

# 2. Build and start the platform (the initialisers are idempotent)
docker compose up -d --build --wait

# 3. (Optional) Data Serving
docker compose --profile serving up -d --wait data-serving
```

Local access (default ports, configurable in `.env`):

- Airflow: http://127.0.0.1:8088 (user `AIRFLOW_ADMIN_USER` / `AIRFLOW_ADMIN_PASSWORD`).
- SILO console: http://127.0.0.1:9001.
- RabbitMQ management: http://127.0.0.1:15672.

## Operations

```bash
docker compose ps                      # status and healthchecks
docker compose logs -f <service>       # logs of one service
docker compose stop                    # stop without deleting anything
docker compose down                    # remove containers; volumes are kept
```

> **Never** run `docker compose down -v` without a backup: it deletes the data volumes.

## Development environment and tests

```bash
uv sync --locked --all-extras                    # reproducible local environment from uv.lock
uv run --locked --all-extras pytest              # every test (requires the running stack)
uv run --locked pytest tests/test_repository.py  # static checks only, no Docker
```

The tests in `tests/infrastructure/` run against the real stack: database isolation, read-only
Data Serving, per-account S3 permissions, presigned URLs, Object Lock, Parquet with Polars,
CeleryExecutor per queue, remote logs and log shipping.

Airflow dependencies follow the official Airflow 3.4.1 constraints. After changing dependencies:

```bash
python scripts/sync_airflow_constraints.py --check   # detects drift from Airflow
uv lock
```

## Layout

```
compose.yaml                  services, networks, volumes and resource limits
infrastructure/               Dockerfiles, initialisers (PostgreSQL, SILO, RabbitMQ, Airflow) and configuration
orchestration/airflow/dags/   DAGs (for now only a non-production smoke test)
src/avanta_data/              platform package: configuration, storage, logging, serving, workers
migrations/                   Alembic for avanta_analytics (no revisions yet)
scripts/                      .env generation, constraints synchronisation and S3 inventory
tests/                        static and infrastructure tests
docs/                         reports and architecture decision records (ADR)
```

## Security

- Secrets live only in `.env`, which git ignores. Never in the code, the images or the
  documentation.
- Each service uses its own least-privilege account (PostgreSQL, SILO and RabbitMQ).
- `tests/test_repository.py` checks that no secret value from `.env` appears in the repository
  files.
