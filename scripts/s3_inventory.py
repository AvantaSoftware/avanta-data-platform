"""Deterministic (read-only) inventory of the object storage.

Used to compare the state before and after a storage change (e.g. the MinIO -> SILO migration
or a rollback): buckets, versioning, Object Lock and every object version with its size and the
SHA-256 of its content.

Usage:
    uv run python scripts/s3_inventory.py --endpoint http://127.0.0.1:9000 > inventory.txt

Credentials are read from MINIO_ROOT_USER / MINIO_ROOT_PASSWORD (environment or .env); they are
never printed.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import sys
from pathlib import Path

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError


def _read_env_file(path: Path) -> dict[str, str]:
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
            # Same as Docker Compose: in unquoted values, " #" starts a comment.
            value = value.split(" #", 1)[0].split("\t#", 1)[0].strip()
        values[key.strip()] = value
    return values


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--endpoint", default="http://127.0.0.1:9000")
    parser.add_argument("--env-file", default=".env", type=Path)
    args = parser.parse_args()

    env = {**_read_env_file(args.env_file), **os.environ}
    s3 = boto3.client(
        "s3",
        endpoint_url=args.endpoint,
        aws_access_key_id=env["MINIO_ROOT_USER"],
        aws_secret_access_key=env["MINIO_ROOT_PASSWORD"],
        region_name=env.get("MINIO_REGION", "us-east-1"),
        config=Config(s3={"addressing_style": "path"}, retries={"mode": "standard"}),
    )

    buckets = sorted(b["Name"] for b in s3.list_buckets()["Buckets"])
    print("## buckets")
    for name in buckets:
        versioning = s3.get_bucket_versioning(Bucket=name).get("Status", "Unversioned")
        try:
            lock_cfg = s3.get_object_lock_configuration(Bucket=name)["ObjectLockConfiguration"]
            lock = lock_cfg.get("ObjectLockEnabled", "Disabled")
            rule = lock_cfg.get("Rule")
            if rule:
                lock += f" rule={rule}"
        except ClientError:
            lock = "Disabled"
        print(f"{name} versioning={versioning} object_lock={lock}")

    print("## object versions (bucket/key version_id is_latest size sha256)")
    total = 0
    for name in buckets:
        paginator = s3.get_paginator("list_object_versions")
        for page in paginator.paginate(Bucket=name):
            for v in page.get("Versions", []):
                body = s3.get_object(Bucket=name, Key=v["Key"], VersionId=v["VersionId"])["Body"]
                digest = hashlib.sha256(body.read()).hexdigest()
                print(f"{name}/{v['Key']} {v['VersionId']} {v['IsLatest']} {v['Size']} {digest}")
                total += 1
            for m in page.get("DeleteMarkers", []):
                print(f"{name}/{m['Key']} {m['VersionId']} {m['IsLatest']} delete-marker -")
                total += 1
    print(f"## total {total}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
