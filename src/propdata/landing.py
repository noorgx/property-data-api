"""S3 landing zone: every file loaded is kept as published, keyed by source, date and content hash."""

import datetime as dt

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from .settings import settings


def s3(public: bool = False):
    return boto3.client(
        "s3", endpoint_url=settings.s3_public_endpoint if public else settings.s3_endpoint,
        aws_access_key_id=settings.s3_key, aws_secret_access_key=settings.s3_secret, region_name="eu-west-2",
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}))


def ensure_bucket(client=None) -> None:
    client = client or s3()
    try:
        client.head_bucket(Bucket=settings.s3_bucket)
    except ClientError:
        client.create_bucket(Bucket=settings.s3_bucket, CreateBucketConfiguration={"LocationConstraint": "eu-west-2"})


def land(source: str, body: bytes, sha256: str, day: dt.date | None = None, client=None) -> str:
    day = day or dt.date.today()
    key = f"landing/{source}/{day.isoformat()}/{sha256[:16]}.csv"
    (client or s3()).put_object(Bucket=settings.s3_bucket, Key=key, Body=body, ContentType="text/csv",
                                Metadata={"sha256": sha256})
    return key


def put(key: str, body: bytes, content_type: str, client=None) -> str:
    (client or s3()).put_object(Bucket=settings.s3_bucket, Key=key, Body=body, ContentType=content_type)
    return key


def list_feeds(limit_days: int = 14, client=None) -> list[dict]:
    client = client or s3()
    out = client.list_objects_v2(Bucket=settings.s3_bucket, Prefix="feeds/").get("Contents", [])
    out.sort(key=lambda o: o["Key"], reverse=True)
    days = sorted({o["Key"].split("/")[1] for o in out}, reverse=True)[:limit_days]
    return [o for o in out if o["Key"].split("/")[1] in days]


def presign(key: str, seconds: int = 3600) -> str:
    return s3(public=True).generate_presigned_url("get_object", Params={"Bucket": settings.s3_bucket, "Key": key}, ExpiresIn=seconds)
