"""S3 client (boto3) for MinIO.

Shared configuration: path-style addressing (MinIO does not use per-bucket subdomains), bounded
standard retries and a checksum computed on every write, which MinIO validates before accepting
the object. It contains no dataset-writing logic: that arrives with the pipeline.
"""

import boto3
from botocore.client import BaseClient
from botocore.config import Config

from avanta_data.config.settings import ObjectStorageSettings


def create_s3_client(storage: ObjectStorageSettings) -> BaseClient:
    config = Config(
        region_name=storage.region,
        signature_version="s3v4",
        s3={"addressing_style": "path"},
        connect_timeout=storage.connect_timeout_s,
        read_timeout=storage.read_timeout_s,
        retries={"mode": "standard", "max_attempts": storage.max_attempts},
        request_checksum_calculation="when_supported",
        response_checksum_validation="when_supported",
    )
    return boto3.client(
        "s3",
        endpoint_url=storage.endpoint_url,
        aws_access_key_id=storage.access_key,
        aws_secret_access_key=storage.secret_key.get_secret_value(),
        config=config,
    )
