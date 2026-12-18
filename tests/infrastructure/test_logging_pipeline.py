"""Service log shipping: Docker (fluentd) -> Fluent Bit -> logs/services/.

Optional variables:
    AVANTA_TEST_OUTAGE_WINDOW  "2026-12-16T22:53:06Z/2026-12-16T22:53:18Z": window during which
        the storage was stopped. Checks that the records produced during the outage were
        delivered afterwards (Fluent Bit on-disk buffer).
"""

from __future__ import annotations

import gzip
import json
from datetime import UTC, datetime, timedelta

import pytest

pytestmark = pytest.mark.infra

CORE_CONTAINERS = (
    "avanta-postgres-1",
    "avanta-rabbitmq-1",
    "avanta-airflow-scheduler-1",
    "avanta-airflow-dag-processor-1",
    "avanta-airflow-worker-etl-1",
    "avanta-airflow-worker-documents-1",
)


def _service_objects(s3_root) -> list[dict]:
    objects: list[dict] = []
    for page in s3_root.get_paginator("list_objects_v2").paginate(Bucket="logs", Prefix="services/"):
        objects.extend(page.get("Contents", []))
    return objects


def _records(s3_root, key: str) -> list[dict]:
    body = s3_root.get_object(Bucket="logs", Key=key)["Body"].read()
    return [json.loads(line) for line in gzip.decompress(body).decode().splitlines() if line]


def test_core_services_ship_logs(s3_root):
    containers = {o["Key"].split("/")[1] for o in _service_objects(s3_root)}
    missing = [c for c in CORE_CONTAINERS if c not in containers]
    assert not missing, f"no logs in logs/services/: {missing}"


def test_logs_are_recent_and_structured(s3_root):
    objects = _service_objects(s3_root)
    newest = max(objects, key=lambda o: o["LastModified"])
    # upload_timeout (5 min by default) + margin.
    assert datetime.now(UTC) - newest["LastModified"] < timedelta(minutes=15), newest["LastModified"]
    assert newest["Key"].endswith(".jsonl.gz")
    record = _records(s3_root, newest["Key"])[0]
    assert {"date", "container_name", "source"} <= record.keys()


def test_logs_survive_storage_outage(s3_root, env):
    window = env.get("AVANTA_TEST_OUTAGE_WINDOW")
    if not window:
        pytest.skip("set AVANTA_TEST_OUTAGE_WINDOW=start/end (UTC) after stopping the storage")
    start, end = window.split("/")
    delivered_after: list[str] = []
    for obj in _service_objects(s3_root):
        if obj["LastModified"].strftime("%Y-%m-%dT%H:%M:%SZ") <= end:
            continue
        for record in _records(s3_root, obj["Key"]):
            if start <= record["date"][:19] + "Z" <= end:
                delivered_after.append(record["container_name"])
    assert delivered_after, "records produced during the outage were not delivered"
