"""Almacenamiento de objetos (MinIO/SILO): buckets, permisos por cuenta, URLs
prefirmadas, checksums, Object Lock y lectura/escritura Parquet con Polars."""

from __future__ import annotations

import base64
import hashlib
from datetime import UTC, datetime, timedelta

import httpx
import polars as pl
import pytest
from botocore.exceptions import ClientError

pytestmark = pytest.mark.infra

# Debe coincidir con infrastructure/minio/init/init.sh (nombre: versionado, object lock).
EXPECTED_BUCKETS = {
    "bronze": ("Enabled", False),
    "staging": (None, False),
    "silver": (None, False),
    "gold": ("Enabled", False),
    "documents": ("Enabled", False),
    "history": ("Enabled", True),
    "logs": (None, False),
    "audit": ("Enabled", True),
    "manifests": ("Enabled", False),
    "quarantine": (None, False),
}


def _denied(call) -> None:
    with pytest.raises(ClientError) as exc:
        call()
    assert exc.value.response["Error"]["Code"] in {"AccessDenied", "403"}, exc.value.response


@pytest.mark.parametrize("bucket", sorted(EXPECTED_BUCKETS))
def test_bucket_exists_with_expected_protection(s3_root, bucket):
    versioning, locked = EXPECTED_BUCKETS[bucket]
    s3_root.head_bucket(Bucket=bucket)
    assert s3_root.get_bucket_versioning(Bucket=bucket).get("Status") == versioning
    try:
        cfg = s3_root.get_object_lock_configuration(Bucket=bucket)["ObjectLockConfiguration"]
        has_lock = cfg.get("ObjectLockEnabled") == "Enabled"
        # Sin retención por defecto: la política de retención está pendiente de negocio.
        assert "Rule" not in cfg
    except ClientError:
        has_lock = False
    assert has_lock is locked


def test_processing_reads_and_writes_working_layers(s3_processing, test_prefix):
    for bucket in ("staging", "silver", "gold", "quarantine"):
        key = f"{test_prefix}/rw.txt"
        s3_processing.put_object(Bucket=bucket, Key=key, Body=b"ok")
        assert s3_processing.get_object(Bucket=bucket, Key=key)["Body"].read() == b"ok"
        s3_processing.delete_object(Bucket=bucket, Key=key)


def test_processing_cannot_delete_immutable_layers(s3_processing, test_prefix):
    for bucket in ("bronze", "documents", "history", "audit", "manifests"):
        key = f"{test_prefix}/append-only.txt"
        s3_processing.put_object(Bucket=bucket, Key=key, Body=b"evidence")
        _denied(lambda b=bucket, k=key: s3_processing.delete_object(Bucket=b, Key=k))


def test_processing_has_no_access_to_logs(s3_processing, test_prefix):
    _denied(lambda: s3_processing.put_object(Bucket="logs", Key=f"{test_prefix}/x", Body=b"x"))


def test_serving_is_read_only_and_scoped(s3_root, s3_serving, test_prefix):
    s3_root.put_object(Bucket="gold", Key=f"{test_prefix}/served.txt", Body=b"gold")
    s3_root.put_object(Bucket="silver", Key=f"{test_prefix}/private.txt", Body=b"silver")
    s3_root.put_object(Bucket="documents", Key=f"{test_prefix}/raw.txt", Body=b"raw")
    s3_root.put_object(Bucket="documents", Key=f"redactados/{test_prefix}/ok.txt", Body=b"red")

    assert s3_serving.get_object(Bucket="gold", Key=f"{test_prefix}/served.txt")["Body"].read() == b"gold"
    s3_serving.list_objects_v2(Bucket="gold", Prefix=test_prefix)
    assert (
        s3_serving.get_object(Bucket="documents", Key=f"redactados/{test_prefix}/ok.txt")["Body"].read()
        == b"red"
    )
    _denied(lambda: s3_serving.put_object(Bucket="gold", Key=f"{test_prefix}/w.txt", Body=b"w"))
    _denied(lambda: s3_serving.delete_object(Bucket="gold", Key=f"{test_prefix}/served.txt"))
    _denied(lambda: s3_serving.get_object(Bucket="silver", Key=f"{test_prefix}/private.txt"))
    _denied(lambda: s3_serving.get_object(Bucket="documents", Key=f"{test_prefix}/raw.txt"))


def test_airflow_logs_account_is_limited_to_airflow_prefix(s3_airflow_logs, test_prefix):
    s3_airflow_logs.put_object(Bucket="logs", Key=f"airflow/{test_prefix}/t.log", Body=b"log")
    assert s3_airflow_logs.get_object(Bucket="logs", Key=f"airflow/{test_prefix}/t.log")["Body"].read()
    _denied(lambda: s3_airflow_logs.put_object(Bucket="logs", Key=f"services/{test_prefix}/x", Body=b"x"))
    _denied(lambda: s3_airflow_logs.get_object(Bucket="bronze", Key="anything"))


def test_log_shipper_is_write_only_on_services_prefix(s3_log_shipper, test_prefix):
    key = f"services/{test_prefix}/batch.jsonl.gz"
    s3_log_shipper.put_object(Bucket="logs", Key=key, Body=b"batch")
    _denied(lambda: s3_log_shipper.get_object(Bucket="logs", Key=key))
    _denied(lambda: s3_log_shipper.put_object(Bucket="logs", Key=f"airflow/{test_prefix}/x", Body=b"x"))
    _denied(lambda: s3_log_shipper.delete_object(Bucket="logs", Key=key))


def test_presigned_urls(s3_processing, test_prefix):
    key = f"{test_prefix}/presigned.txt"
    put_url = s3_processing.generate_presigned_url(
        "put_object", Params={"Bucket": "staging", "Key": key}, ExpiresIn=120
    )
    assert httpx.put(put_url, content=b"via-presigned", timeout=10).status_code == 200

    get_url = s3_processing.generate_presigned_url(
        "get_object", Params={"Bucket": "staging", "Key": key}, ExpiresIn=120
    )
    response = httpx.get(get_url, timeout=10)
    assert response.status_code == 200 and response.content == b"via-presigned"

    assert "X-Amz-Algorithm=AWS4-HMAC-SHA256" in get_url  # SigV4, nunca SigV2
    signature = get_url.rsplit("X-Amz-Signature=", 1)[1][:64]
    forged = "0" * 64 if signature != "0" * 64 else "1" * 64
    assert httpx.get(get_url.replace(signature, forged), timeout=10).status_code == 403


def test_sha256_checksum_roundtrip(s3_processing, test_prefix):
    body = b"checksum-payload" * 1024
    expected = base64.b64encode(hashlib.sha256(body).digest()).decode()
    key = f"{test_prefix}/checksum.bin"
    s3_processing.put_object(Bucket="silver", Key=key, Body=body, ChecksumAlgorithm="SHA256")
    head = s3_processing.head_object(Bucket="silver", Key=key, ChecksumMode="ENABLED")
    assert head["ChecksumSHA256"] == expected

    # Un checksum incorrecto debe rechazarse sin almacenar el objeto.
    with pytest.raises(ClientError):
        s3_processing.put_object(
            Bucket="silver",
            Key=f"{test_prefix}/bad.bin",
            Body=body,
            ChecksumSHA256=base64.b64encode(hashlib.sha256(b"other").digest()).decode(),
        )


def test_object_lock_governance_blocks_deletion(s3_root, test_prefix):
    """Una versión con retención GOVERNANCE no se borra sin bypass explícito.

    Se usa GOVERNANCE (reversible por la cuenta raíz) para no dejar objetos
    inamovibles: la limpieza final usa BypassGovernanceRetention.
    """
    key = f"{test_prefix}/locked.txt"
    version = s3_root.put_object(
        Bucket="audit",
        Key=key,
        Body=b"evidence",
        ObjectLockMode="GOVERNANCE",
        ObjectLockRetainUntilDate=datetime.now(UTC) + timedelta(days=1),
    )["VersionId"]
    retention = s3_root.get_object_retention(Bucket="audit", Key=key, VersionId=version)
    assert retention["Retention"]["Mode"] == "GOVERNANCE"
    with pytest.raises(ClientError) as exc:
        s3_root.delete_object(Bucket="audit", Key=key, VersionId=version)
    # AWS responde AccessDenied; MinIO/SILO responde InvalidRequest ("WORM protected").
    assert exc.value.response["Error"]["Code"] in {"AccessDenied", "InvalidRequest"}
    s3_root.delete_object(Bucket="audit", Key=key, VersionId=version, BypassGovernanceRetention=True)


def test_parquet_roundtrip_with_polars(env, s3_endpoint, test_prefix):
    storage_options = {
        "aws_endpoint_url": s3_endpoint,
        "aws_access_key_id": env["MINIO_PROCESSING_ACCESS_KEY"],
        "aws_secret_access_key": env["MINIO_PROCESSING_SECRET_KEY"],
        "aws_region": env["MINIO_REGION"],
        "aws_allow_http": "true",
    }
    frame = pl.DataFrame(
        {
            "id": [1, 2, 3],
            "name": ["a", "b", "c"],
            "amount": [10.5, None, 3.25],
            "ts": [datetime(2026, 1, 1, tzinfo=UTC)] * 3,
        }
    )
    uri = f"s3://silver/{test_prefix}/roundtrip.parquet"
    frame.write_parquet(uri, storage_options=storage_options)
    assert pl.read_parquet(uri, storage_options=storage_options).equals(frame)
    lazy = pl.scan_parquet(uri, storage_options=storage_options).filter(pl.col("id") > 1).collect()
    assert lazy["id"].to_list() == [2, 3]
