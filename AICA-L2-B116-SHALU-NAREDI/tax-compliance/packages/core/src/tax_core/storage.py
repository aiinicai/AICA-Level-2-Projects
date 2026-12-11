import uuid
from io import BytesIO

import boto3
from botocore.client import Config

from tax_core.config import get_settings

settings = get_settings()


def _client():
    return boto3.client(
        "s3",
        endpoint_url=settings.s3_endpoint,
        aws_access_key_id=settings.s3_access_key,
        aws_secret_access_key=settings.s3_secret_key,
        region_name=settings.s3_region,
        config=Config(signature_version="s3v4"),
    )


def ensure_bucket() -> None:
    client = _client()
    try:
        client.head_bucket(Bucket=settings.s3_bucket)
    except Exception:
        client.create_bucket(Bucket=settings.s3_bucket)


def storage_key(org_id: uuid.UUID, kind: str, filename: str) -> str:
    safe = filename.replace("\\", "/").split("/")[-1]
    return f"orgs/{org_id}/{kind}/{uuid.uuid4()}_{safe}"


def upload_bytes(data: bytes, key: str, content_type: str | None = None) -> str:
    ensure_bucket()
    extra = {"ContentType": content_type} if content_type else {}
    _client().put_object(Bucket=settings.s3_bucket, Key=key, Body=data, **extra)
    return key


def download_bytes(key: str) -> bytes:
    buf = BytesIO()
    _client().download_fileobj(settings.s3_bucket, key, buf)
    return buf.getvalue()