from __future__ import annotations

import io
import os
from pathlib import Path

import boto3
from botocore.client import Config
from botocore.exceptions import ClientError

from app.config import get_settings

_ensured = False
_LOCAL_ROOT = Path(os.getenv("LOCAL_OBJECT_ROOT", "/var/lib/raptorscout/objects"))


def _use_local() -> bool:
    settings = get_settings()
    return settings.testing or os.getenv("USE_LOCAL_OBJECT_STORE") == "1"


def _client():
    settings = get_settings()
    scheme = "https" if settings.minio_use_ssl else "http"
    return boto3.client(
        "s3",
        endpoint_url=f"{scheme}://{settings.minio_endpoint}",
        aws_access_key_id=settings.minio_access_key,
        aws_secret_access_key=settings.minio_secret_key,
        config=Config(signature_version="s3v4"),
        region_name="us-east-1",
    )


def ensure_bucket() -> None:
    global _ensured
    if _ensured:
        return
    settings = get_settings()
    client = _client()
    try:
        client.head_bucket(Bucket=settings.minio_bucket)
    except ClientError:
        client.create_bucket(Bucket=settings.minio_bucket)
    _ensured = True


def put_bytes(object_key: str, data: bytes, content_type: str) -> str:
    if _use_local():
        path = _LOCAL_ROOT / object_key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return object_key
    settings = get_settings()
    ensure_bucket()
    _client().put_object(
        Bucket=settings.minio_bucket,
        Key=object_key,
        Body=io.BytesIO(data),
        ContentType=content_type,
    )
    return object_key


def get_bytes(object_key: str) -> bytes:
    return get_pdf(object_key)


def put_pdf(object_key: str, data: bytes) -> str:
    if _use_local():
        path = _LOCAL_ROOT / object_key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return object_key
    settings = get_settings()
    ensure_bucket()
    _client().put_object(
        Bucket=settings.minio_bucket,
        Key=object_key,
        Body=io.BytesIO(data),
        ContentType="application/pdf",
    )
    return object_key


def get_pdf(object_key: str) -> bytes:
    if _use_local():
        return (_LOCAL_ROOT / object_key).read_bytes()
    settings = get_settings()
    obj = _client().get_object(Bucket=settings.minio_bucket, Key=object_key)
    return obj["Body"].read()


def presign_get(object_key: str) -> str:
    if _use_local():
        return f"/api/applications/local/{object_key}"
    settings = get_settings()
    ensure_bucket()
    return _client().generate_presigned_url(
        "get_object",
        Params={"Bucket": settings.minio_bucket, "Key": object_key},
        ExpiresIn=int(settings.presign_expires_seconds),
    )


def object_key_for(user_id: str, application_id: str) -> str:
    return f"users/{user_id}/applications/{application_id}.pdf"
