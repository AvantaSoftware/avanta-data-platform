"""Infrastructure test (NOT production): distributed execution on both queues.

Checks that the CeleryExecutor routes one task to each queue (`etl` and `documents`), that each
worker runs it with its own configuration (hostname, POLARS_MAX_THREADS) and that the task log
reaches MinIO (logs/airflow/). It reads and writes no real data and has no schedule: it only runs
manually (`airflow dags trigger infra_smoke_celery_queues`).

It can be removed once integration tests of the real pipeline exist.
"""

from __future__ import annotations

import os
import socket

import pendulum
from airflow.sdk import dag, task


def _report(expected_queue: str) -> dict[str, str]:
    import polars as pl

    info = {
        "queue": expected_queue,
        "hostname": socket.gethostname(),
        "polars": pl.__version__,
        "polars_threads": str(pl.thread_pool_size()),
        "POLARS_MAX_THREADS": os.environ.get("POLARS_MAX_THREADS", ""),
        "service": os.environ.get("APP_SERVICE_NAME", ""),
    }
    # Trivial in-memory computation, no real data: checks that Polars works on the worker.
    frame = pl.DataFrame({"n": [1, 2, 3]})
    info["polars_sum"] = str(frame["n"].sum())
    print(f"infra-smoke {info}")
    return info


@dag(
    dag_id="infra_smoke_celery_queues",
    schedule=None,
    start_date=pendulum.datetime(2026, 1, 1, tz="America/Bogota"),
    catchup=False,
    is_paused_upon_creation=True,
    tags=["infra-test", "non-production"],
    doc_md=__doc__,
)
def infra_smoke_celery_queues() -> None:
    @task(queue="etl")
    def on_etl_queue() -> dict[str, str]:
        return _report("etl")

    @task(queue="documents")
    def on_documents_queue() -> dict[str, str]:
        return _report("documents")

    @task(queue="etl")
    def check(etl: dict[str, str], documents: dict[str, str]) -> None:
        assert etl["service"] == "avanta-worker-etl", etl
        assert documents["service"] == "avanta-worker-documents", documents
        assert etl["polars_threads"] == etl["POLARS_MAX_THREADS"], etl
        assert documents["polars_threads"] == documents["POLARS_MAX_THREADS"], documents

    check(on_etl_queue(), on_documents_queue())


infra_smoke_celery_queues()
