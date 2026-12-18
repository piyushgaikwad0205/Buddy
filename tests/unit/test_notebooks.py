import asyncio
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.api.app import app
from backend.db.notebook_repositories import (
    InMemoryNotebookRepository,
    NotebookSourceData,
    SQLAlchemyNotebookRepository,
)
from backend.db.models import Base
from backend.schemas.notebooks import NotebookSourceStatus
from backend.services.notebook_service import (
    NotebookNotFoundError,
    NotebookService,
    _filter_document_results,
    _validate_web_url,
)
from backend.services.notebook_rag import S3NotebookSourceStore
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine


class NotebookTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        async with self.engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        self.sessions = async_sessionmaker(self.engine, expire_on_commit=False)

    async def asyncTearDown(self) -> None:
        await self.engine.dispose()

    async def test_sql_repository_scopes_notebooks_sources_and_messages(self) -> None:
        repository = SQLAlchemyNotebookRepository(self.sessions)
        notebook = await repository.create_notebook("book-1", "owner-1", "Biology")
        now = datetime.now(timezone.utc)
        source = NotebookSourceData(
            source_id="source-1",
            notebook_id=notebook.notebook_id,
            owner_id="owner-1",
            name="syllabus.pdf",
            source_type="document",
            status=NotebookSourceStatus.QUEUED.value,
            content_type="application/pdf",
            source_url=None,
            object_key="notebooks/book-1/sources/source-1/syllabus.pdf",
            size_bytes=512,
            bedrock_data_source_id=None,
            ingestion_job_id=None,
            error_detail=None,
            created_at=now,
            updated_at=now,
        )
        await repository.create_source(source)

        self.assertIsNotNone(
            await repository.get_owned_notebook("book-1", "owner-1")
        )
        self.assertIsNone(await repository.get_owned_notebook("book-1", "owner-2"))
        self.assertIsNone(
            await repository.get_source("source-1", "book-1", "owner-2")
        )
        self.assertEqual(
            (await repository.list_sources("book-1", "owner-1"))[0].name,
            "syllabus.pdf",
        )

    async def test_in_memory_repository_hides_notebook_from_other_owner(self) -> None:
        service = NotebookService(InMemoryNotebookRepository())
        notebook = await service.create_notebook("owner-1", "  Physics  ")
        self.assertEqual(notebook.title, "Physics")
        with self.assertRaises(NotebookNotFoundError):
            await service.get_notebook(notebook.notebook_id, "owner-2")

    def test_upload_validation_checks_supported_types_and_content(self) -> None:
        name, source_type, content_type = S3NotebookSourceStore.validate_upload(
            r"C:\school\syllabus.pdf", b"%PDF-1.7\ncontent"
        )
        self.assertEqual(name, "syllabus.pdf")
        self.assertEqual(source_type, "document")
        self.assertEqual(content_type, "application/pdf")

        with self.assertRaisesRegex(ValueError, "contents do not match"):
            S3NotebookSourceStore.validate_upload("notes.pdf", b"not a PDF")
        with self.assertRaisesRegex(ValueError, "not supported"):
            S3NotebookSourceStore.validate_upload("script.exe", b"binary")

    def test_web_source_rejects_private_hosts_and_normalizes_public_url(self) -> None:
        self.assertEqual(
            _validate_web_url("https://Example.com"),
            "https://example.com/",
        )
        for value in (
            "http://localhost/private",
            "http://192.168.1.10/",
            "https://example.local/",
        ):
            with self.subTest(value=value), self.assertRaises(ValueError):
                _validate_web_url(value)

    def test_retrieval_post_filter_drops_other_notebooks(self) -> None:
        now = datetime.now(timezone.utc)
        own_source = NotebookSourceData(
            source_id="own-source",
            notebook_id="own-book",
            owner_id="owner-1",
            name="own.pdf",
            source_type="document",
            status="available",
            content_type="application/pdf",
            source_url=None,
            object_key="notebooks/own-book/sources/own-source/own.pdf",
            size_bytes=50,
            bedrock_data_source_id=None,
            ingestion_job_id=None,
            error_detail=None,
            created_at=now,
            updated_at=now,
        )
        other_source = NotebookSourceData(
            source_id="other-source",
            notebook_id="other-book",
            owner_id="owner-2",
            name="other.pdf",
            source_type="document",
            status="available",
            content_type="application/pdf",
            source_url=None,
            object_key="notebooks/other-book/sources/other-source/other.pdf",
            size_bytes=50,
            bedrock_data_source_id=None,
            ingestion_job_id=None,
            error_detail=None,
            created_at=now,
            updated_at=now,
        )
        results = [
            {
                "metadata": {"source_id": "other-source"},
                "content": {"text": "Other user's private content"},
            },
            {
                "metadata": {"source_id": "own-source"},
                "content": {"text": "My syllabus content"},
            },
        ]
        filtered = _filter_document_results(
            results, [own_source], set()
        )
        self.assertEqual(len(filtered), 1)
        self.assertEqual(filtered[0]["text"], "My syllabus content")
        self.assertNotEqual(filtered[0]["source_id"], other_source.source_id)

    def test_notebook_api_crud_is_owner_scoped(self) -> None:
        with patch.dict("os.environ", {"AUTH_ENABLED": "false"}):
            with TestClient(app) as client:
                created = client.post(
                    "/api/v1/notebooks",
                    json={"title": "Chemistry"},
                )
                self.assertEqual(created.status_code, 201)
                notebook_id = created.json()["notebook_id"]

                listed = client.get("/api/v1/notebooks")
                self.assertEqual(listed.status_code, 200)
                self.assertEqual(listed.json()[0]["title"], "Chemistry")

                renamed = client.patch(
                    f"/api/v1/notebooks/{notebook_id}",
                    json={"title": "Organic chemistry"},
                )
                self.assertEqual(renamed.status_code, 200)
                self.assertEqual(renamed.json()["title"], "Organic chemistry")

                not_configured = client.post(
                    f"/api/v1/notebooks/{notebook_id}/sources/files",
                    headers={"X-File-Name": "notes.txt"},
                    content=b"Lecture notes",
                )
                self.assertEqual(not_configured.status_code, 503)


if __name__ == "__main__":
    unittest.main()
