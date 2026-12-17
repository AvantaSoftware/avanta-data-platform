"""Fixtures de las pruebas de infraestructura.

Estas pruebas se ejecutan contra el stack local en marcha (`docker compose up -d`)
desde el anfitrión, a través de los puertos publicados en 127.0.0.1. Leen la
configuración del archivo `.env` (o de variables de entorno, que tienen
prioridad) y nunca imprimen secretos.

Variables opcionales para dirigir las pruebas a otro destino:
    AVANTA_TEST_S3_ENDPOINT   p. ej. http://127.0.0.1:19000 (ensayo de migración)
"""

from __future__ import annotations

import os
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest
from botocore.client import BaseClient

from avanta_data.config.settings import ObjectStorageSettings
from avanta_data.storage.object_storage.client import create_s3_client

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def read_env_file(path: Path) -> dict[str, str]:
    """Lee un archivo .env con las mismas reglas básicas que Docker Compose."""
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        value = value.strip()
        if value[:1] in {'"', "'"} and value.count(value[0]) >= 2:
            value = value[1 : value.index(value[0], 1)]
        else:
            value = value.split(" #", 1)[0].split("\t#", 1)[0].strip()
        values[key.strip()] = value
    return values


@pytest.fixture(scope="session")
def env() -> dict[str, str]:
    values = {**read_env_file(PROJECT_ROOT / ".env"), **os.environ}
    if "MINIO_ROOT_USER" not in values:
        pytest.fail("No se encontró .env: ejecute `python scripts/init_env.py` y levante el stack.")
    return values


@pytest.fixture(scope="session")
def run_id() -> str:
    """Identificador único de la ejecución, usado como prefijo de objetos de prueba."""
    return uuid.uuid4().hex[:12]


# ------------------------------------------------------------------------------------------
# Almacenamiento de objetos
# ------------------------------------------------------------------------------------------
@pytest.fixture(scope="session")
def s3_endpoint(env: dict[str, str]) -> str:
    return env.get("AVANTA_TEST_S3_ENDPOINT") or f"http://127.0.0.1:{env['MINIO_API_HOST_PORT']}"


@pytest.fixture(scope="session")
def make_s3(env: dict[str, str], s3_endpoint: str):
    """Clientes creados con la misma fábrica que usa la plataforma (SigV4, checksums)."""

    def _make(access_key: str, secret_key: str) -> BaseClient:
        return create_s3_client(
            ObjectStorageSettings(
                endpoint_url=s3_endpoint,
                access_key=access_key,
                secret_key=secret_key,
                region=env["MINIO_REGION"],
                read_timeout_s=20,
                max_attempts=2,
            )
        )

    return _make


@pytest.fixture(scope="session")
def s3_root(env, make_s3) -> BaseClient:
    return make_s3(env["MINIO_ROOT_USER"], env["MINIO_ROOT_PASSWORD"])


@pytest.fixture(scope="session")
def s3_processing(env, make_s3) -> BaseClient:
    return make_s3(env["MINIO_PROCESSING_ACCESS_KEY"], env["MINIO_PROCESSING_SECRET_KEY"])


@pytest.fixture(scope="session")
def s3_serving(env, make_s3) -> BaseClient:
    return make_s3(env["MINIO_SERVING_ACCESS_KEY"], env["MINIO_SERVING_SECRET_KEY"])


@pytest.fixture(scope="session")
def s3_airflow_logs(env, make_s3) -> BaseClient:
    return make_s3(env["MINIO_AIRFLOW_LOGS_ACCESS_KEY"], env["MINIO_AIRFLOW_LOGS_SECRET_KEY"])


@pytest.fixture(scope="session")
def s3_log_shipper(env, make_s3) -> BaseClient:
    return make_s3(env["MINIO_LOG_SHIPPER_ACCESS_KEY"], env["MINIO_LOG_SHIPPER_SECRET_KEY"])


@pytest.fixture(scope="session")
def test_prefix(run_id: str, s3_root: BaseClient) -> Iterator[str]:
    """Prefijo de los objetos de prueba; al final borra (cuenta raíz) todas sus versiones."""
    prefix = f"_infra-test/{run_id}"
    yield prefix
    # Algunas políticas sólo permiten subprefijos (logs/airflow/, logs/services/,
    # documents/redactados/): las pruebas escriben bajo "<subprefijo>/<prefix>".
    prefixes = [prefix] + [f"{sub}/{prefix}" for sub in ("airflow", "services", "redactados")]
    for bucket in [b["Name"] for b in s3_root.list_buckets()["Buckets"]]:
        paginator = s3_root.get_paginator("list_object_versions")
        for page in (p for pf in prefixes for p in paginator.paginate(Bucket=bucket, Prefix=pf)):
            for item in page.get("Versions", []) + page.get("DeleteMarkers", []):
                s3_root.delete_object(
                    Bucket=bucket,
                    Key=item["Key"],
                    VersionId=item["VersionId"],
                    BypassGovernanceRetention=True,
                )


# ------------------------------------------------------------------------------------------
# PostgreSQL
# ------------------------------------------------------------------------------------------
@pytest.fixture(scope="session")
def pg_conninfo(env: dict[str, str]):
    def _conninfo(dbname: str, user: str, password: str) -> dict[str, object]:
        return {
            "host": "127.0.0.1",
            "port": int(env["POSTGRES_HOST_PORT"]),
            "dbname": dbname,
            "user": user,
            "password": password,
            "connect_timeout": 5,
            "application_name": "avanta-infra-tests",
        }

    return _conninfo
