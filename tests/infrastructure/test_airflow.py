"""Airflow: salud de componentes, autenticación de la API y prueba extremo a extremo de
CeleryExecutor (RabbitMQ -> worker por cola) con logs remotos en el almacenamiento de objetos.

La prueba extremo a extremo dispara el DAG no productivo `infra_smoke_celery_queues`
y lo deja pausado al terminar.
"""

from __future__ import annotations

import time
from datetime import UTC, datetime

import httpx
import pytest

pytestmark = pytest.mark.infra

SMOKE_DAG = "infra_smoke_celery_queues"


@pytest.fixture(scope="module")
def api_base(env) -> str:
    return f"http://127.0.0.1:{env['AIRFLOW_API_HOST_PORT']}"


@pytest.fixture(scope="module")
def api(env, api_base):
    token = httpx.post(
        f"{api_base}/auth/token",
        json={"username": env["AIRFLOW_ADMIN_USER"], "password": env["AIRFLOW_ADMIN_PASSWORD"]},
        timeout=10,
    )
    assert token.status_code in (200, 201), token.text
    with httpx.Client(
        base_url=f"{api_base}/api/v2",
        headers={"Authorization": f"Bearer {token.json()['access_token']}"},
        timeout=15,
    ) as client:
        yield client


def test_components_are_healthy(api_base):
    health = httpx.get(f"{api_base}/api/v2/monitor/health", timeout=10).json()
    for component in ("metadatabase", "scheduler", "dag_processor"):
        assert health[component]["status"] == "healthy", health


def test_login_rejects_wrong_password(env, api_base):
    response = httpx.post(
        f"{api_base}/auth/token",
        json={"username": env["AIRFLOW_ADMIN_USER"], "password": "wrong-password"},
        timeout=10,
    )
    assert response.status_code == 401


def test_api_requires_authentication(api_base):
    assert httpx.get(f"{api_base}/api/v2/dags", timeout=10).status_code == 401


def test_executor_and_dag_without_import_errors(api):
    errors = api.get("/importErrors").json()
    assert errors["total_entries"] == 0, errors
    dag = api.get(f"/dags/{SMOKE_DAG}").json()
    assert dag["dag_id"] == SMOKE_DAG


def test_celery_routes_tasks_to_each_worker_and_ships_logs(api, s3_root):
    run_id = f"infra-test-{datetime.now(UTC):%Y%m%dT%H%M%S}"
    api.patch(f"/dags/{SMOKE_DAG}", json={"is_paused": False}).raise_for_status()
    try:
        response = api.post(
            f"/dags/{SMOKE_DAG}/dagRuns",
            json={"dag_run_id": run_id, "logical_date": None},
        )
        assert response.status_code in (200, 201), response.text

        deadline = time.monotonic() + 240
        state = None
        while time.monotonic() < deadline:
            state = api.get(f"/dags/{SMOKE_DAG}/dagRuns/{run_id}").json()["state"]
            if state in ("success", "failed"):
                break
            time.sleep(3)
        assert state == "success", f"estado final del DAG run: {state}"
    finally:
        api.patch(f"/dags/{SMOKE_DAG}", json={"is_paused": True})

    tasks = {
        ti["task_id"]: ti
        for ti in api.get(f"/dags/{SMOKE_DAG}/dagRuns/{run_id}/taskInstances").json()["task_instances"]
    }
    assert tasks["on_etl_queue"]["queue"] == "etl"
    assert tasks["on_etl_queue"]["hostname"].startswith("worker-etl")
    assert tasks["on_documents_queue"]["queue"] == "documents"
    assert tasks["on_documents_queue"]["hostname"].startswith("worker-documents")

    # Logs remotos: un archivo por tarea en logs/airflow/dag_id=.../run_id=.../
    prefix = f"airflow/dag_id={SMOKE_DAG}/run_id={run_id}/"
    deadline = time.monotonic() + 60
    keys: list[str] = []
    while time.monotonic() < deadline:
        keys = [o["Key"] for o in s3_root.list_objects_v2(Bucket="logs", Prefix=prefix).get("Contents", [])]
        if len(keys) >= len(tasks):
            break
        time.sleep(3)
    assert len(keys) >= len(tasks), keys
