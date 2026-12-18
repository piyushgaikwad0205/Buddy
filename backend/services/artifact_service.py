import asyncio
import re
import uuid

import boto3
from botocore.client import BaseClient

from backend.core.settings import get_artifact_bucket
from backend.schemas.state import APP_ID_PATTERN

MAX_ARTIFACT_BYTES = 10 * 1024 * 1024
ALLOWED_CONTENT_TYPES = {"application/json", "application/zip"}


class S3ArtifactStore:
    def __init__(self, bucket: str, client: BaseClient | None = None) -> None:
        if not bucket.strip():
            raise ValueError("Artifact bucket name must not be empty.")
        self._bucket = bucket
        self._client = client or boto3.client("s3")

    @classmethod
    def from_environment(cls) -> "S3ArtifactStore | None":
        bucket = get_artifact_bucket()
        return cls(bucket) if bucket else None

    async def put(
        self,
        app_id: str,
        artifact_id: uuid.UUID,
        content: bytes,
        content_type: str = "application/json",
    ) -> str:
        key = self._key(app_id, artifact_id)
        if len(content) > MAX_ARTIFACT_BYTES:
            raise ValueError(
                f"Artifact exceeds the {MAX_ARTIFACT_BYTES}-byte size limit."
            )
        if content_type not in ALLOWED_CONTENT_TYPES:
            raise ValueError("Artifact content type is not supported.")
        await asyncio.to_thread(
            self._client.put_object,
            Bucket=self._bucket,
            Key=key,
            Body=content,
            ContentLength=len(content),
            ContentType=content_type,
        )
        return key

    async def get(
        self, app_id: str, artifact_id: uuid.UUID
    ) -> tuple[bytes, str]:
        key = self._key(app_id, artifact_id)
        response = await asyncio.to_thread(
            self._client.get_object,
            Bucket=self._bucket,
            Key=key,
        )
        body = response["Body"]
        try:
            length = response.get("ContentLength")
            if length is not None and length > MAX_ARTIFACT_BYTES:
                raise ValueError(
                    f"Artifact exceeds the {MAX_ARTIFACT_BYTES}-byte size limit."
                )
            content = await asyncio.to_thread(body.read, MAX_ARTIFACT_BYTES + 1)
            if len(content) > MAX_ARTIFACT_BYTES:
                raise ValueError(
                    f"Artifact exceeds the {MAX_ARTIFACT_BYTES}-byte size limit."
                )
            return content, response.get("ContentType", "application/octet-stream")
        finally:
            await asyncio.to_thread(body.close)

    @staticmethod
    def _key(app_id: str, artifact_id: uuid.UUID) -> str:
        if not re.fullmatch(APP_ID_PATTERN, app_id):
            raise ValueError("Invalid app ID.")
        return f"apps/{app_id}/artifacts/{artifact_id}"
