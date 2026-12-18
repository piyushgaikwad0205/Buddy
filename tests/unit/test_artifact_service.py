import io
import unittest
import uuid

from backend.services.artifact_service import (
    MAX_ARTIFACT_BYTES,
    S3ArtifactStore,
)


class _MemoryS3Client:
    def __init__(self) -> None:
        self.objects: dict[tuple[str, str], tuple[bytes, str]] = {}

    def put_object(self, **kwargs) -> None:
        self.objects[(kwargs["Bucket"], kwargs["Key"])] = (
            kwargs["Body"],
            kwargs["ContentType"],
        )

    def get_object(self, **kwargs) -> dict[str, object]:
        content, content_type = self.objects[(kwargs["Bucket"], kwargs["Key"])]
        return {
            "Body": io.BytesIO(content),
            "ContentLength": len(content),
            "ContentType": content_type,
        }


class S3ArtifactStoreTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.client = _MemoryS3Client()
        self.store = S3ArtifactStore("buddy-artifacts", self.client)
        self.artifact_id = uuid.uuid4()

    async def test_round_trips_supported_artifact(self) -> None:
        key = await self.store.put(
            "app-1",
            self.artifact_id,
            b'{"ok":true}',
        )
        content, content_type = await self.store.get("app-1", self.artifact_id)

        self.assertEqual(key, f"apps/app-1/artifacts/{self.artifact_id}")
        self.assertEqual(content, b'{"ok":true}')
        self.assertEqual(content_type, "application/json")

    async def test_rejects_oversized_artifact(self) -> None:
        with self.assertRaisesRegex(ValueError, "size limit"):
            await self.store.put(
                "app-1",
                self.artifact_id,
                b"x" * (MAX_ARTIFACT_BYTES + 1),
            )

    async def test_rejects_oversized_download_before_returning_content(self) -> None:
        key = f"apps/app-1/artifacts/{self.artifact_id}"
        self.client.objects[("buddy-artifacts", key)] = (
            b"x" * (MAX_ARTIFACT_BYTES + 1),
            "application/json",
        )

        with self.assertRaisesRegex(ValueError, "size limit"):
            await self.store.get("app-1", self.artifact_id)

    async def test_rejects_unsupported_content_type_and_invalid_app_id(self) -> None:
        with self.assertRaisesRegex(ValueError, "content type"):
            await self.store.put(
                "app-1",
                self.artifact_id,
                b"script",
                content_type="text/html",
            )
        with self.assertRaisesRegex(ValueError, "Invalid app ID"):
            await self.store.put(
                "../other-app",
                self.artifact_id,
                b"{}",
            )


if __name__ == "__main__":
    unittest.main()
