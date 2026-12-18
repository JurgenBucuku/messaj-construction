"""S3-compatible object storage (MinIO locally, any S3 provider in staging/production).

Files are never served through the API: clients upload/download with short-lived
presigned URLs. Keys are namespaced: <project_id>/<kind>/<uuid>-<filename>.
"""

from functools import lru_cache
from typing import Any

import boto3

from app.core.config import get_settings


@lru_cache
def get_s3_client() -> Any:
    s = get_settings()
    return boto3.client(
        "s3",
        endpoint_url=s.s3_endpoint_url,
        region_name=s.s3_region,
        aws_access_key_id=s.s3_access_key,
        aws_secret_access_key=s.s3_secret_key,
    )


def presigned_upload(key: str, content_type: str, expires: int = 900) -> str:
    return str(
        get_s3_client().generate_presigned_url(
            "put_object",
            Params={"Bucket": get_settings().s3_bucket, "Key": key, "ContentType": content_type},
            ExpiresIn=expires,
        )
    )


def presigned_download(key: str, expires: int = 900) -> str:
    return str(
        get_s3_client().generate_presigned_url(
            "get_object",
            Params={"Bucket": get_settings().s3_bucket, "Key": key},
            ExpiresIn=expires,
        )
    )


# --------------------------------------------------------------------------- private objects
# Private documents (FR-024) are written and read only by the API after an authorization
# check, so no public or long-lived URL to a contract ever exists.

_MEMORY: dict[str, tuple[bytes, str]] = {}


def put_object(key: str, data: bytes, content_type: str) -> None:
    if get_settings().storage_backend == "memory":
        _MEMORY[key] = (data, content_type)
        return
    get_s3_client().put_object(
        Bucket=get_settings().s3_bucket, Key=key, Body=data, ContentType=content_type
    )


def get_object(key: str) -> bytes:
    if get_settings().storage_backend == "memory":
        return _MEMORY[key][0]
    obj = get_s3_client().get_object(Bucket=get_settings().s3_bucket, Key=key)
    return bytes(obj["Body"].read())


def delete_object(key: str) -> None:
    """Compensate a failed database write for a newly generated storage key."""
    if get_settings().storage_backend == "memory":
        _MEMORY.pop(key, None)
    else:
        get_s3_client().delete_object(Bucket=get_settings().s3_bucket, Key=key)
