import os
from datetime import timedelta

from minio import Minio
from minio.error import S3Error


def storage():
    return Minio(
        os.environ["MINIO_ENDPOINT"],
        access_key=os.environ["MINIO_ACCESS_KEY"],
        secret_key=os.environ["MINIO_SECRET_KEY"],
        secure=os.getenv("MINIO_SECURE", "false").lower() == "true",
    ), os.getenv("MINIO_BUCKET", "knowledge")


def upload_url(key: str) -> str:
    client, bucket = storage()
    if not client.bucket_exists(bucket):
        try:
            client.make_bucket(bucket)
        except S3Error as exc:
            if exc.code != "BucketAlreadyOwnedByYou":
                raise
    return client.presigned_put_object(bucket, key, expires=timedelta(minutes=3))
