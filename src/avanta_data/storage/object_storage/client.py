"""Cliente S3 (boto3) para MinIO.

Configuración común: direccionamiento por ruta (MinIO no usa subdominios por bucket),
reintentos estándar con límite y cálculo de suma de verificación en cada escritura, que MinIO
valida antes de aceptar el objeto. No contiene lógica de escritura de datasets: eso llega con
el pipeline.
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
