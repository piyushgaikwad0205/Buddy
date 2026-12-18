import asyncio
import json
import os
import re
import uuid
from pathlib import PurePosixPath
from typing import Any

import boto3
from botocore.client import BaseClient
from botocore.config import Config

from backend.core.settings import get_aws_region


class NotebookRagNotConfigured(RuntimeError):
    pass


class NotebookRagCapacityError(RuntimeError):
    pass


class S3NotebookSourceStore:
    MAX_DOCUMENT_BYTES = 50 * 1024 * 1024
    MAX_IMAGE_BYTES = 3_750_000

    _CONTENT_TYPES = {
        ".pdf": ("document", "application/pdf"),
        ".doc": ("document", "application/msword"),
        ".docx": (
            "document",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ),
        ".txt": ("document", "text/plain"),
        ".md": ("document", "text/markdown"),
        ".html": ("document", "text/html"),
        ".csv": ("document", "text/csv"),
        ".xls": ("document", "application/vnd.ms-excel"),
        ".xlsx": (
            "document",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ),
        ".jpg": ("image", "image/jpeg"),
        ".jpeg": ("image", "image/jpeg"),
        ".png": ("image", "image/png"),
    }

    def __init__(self, bucket: str, client: BaseClient | None = None) -> None:
        if not bucket.strip():
            raise ValueError("Notebook source bucket name must not be empty.")
        self._bucket = bucket
        self._client = client or boto3.client(
            "s3",
            region_name=get_aws_region(),
            config=Config(retries={"max_attempts": 5, "mode": "adaptive"}),
        )

    @classmethod
    def from_environment(cls) -> "S3NotebookSourceStore | None":
        bucket = os.getenv("S3_NOTEBOOK_SOURCE_BUCKET")
        if not bucket:
            return None
        return cls(bucket)

    @classmethod
    def validate_upload(
        cls, filename: str, content: bytes
    ) -> tuple[str, str, str]:
        safe_name = cls.safe_filename(filename)
        extension = PurePosixPath(safe_name).suffix.lower()
        details = cls._CONTENT_TYPES.get(extension)
        if details is None:
            raise ValueError("This file type is not supported.")
        source_type, content_type = details
        max_bytes = (
            cls.MAX_IMAGE_BYTES if source_type == "image" else cls.MAX_DOCUMENT_BYTES
        )
        if not content:
            raise ValueError("The uploaded file is empty.")
        if len(content) > max_bytes:
            raise ValueError(
                f"The file exceeds the {max_bytes}-byte limit for this file type."
            )
        cls._validate_file_signature(extension, content)
        return safe_name, source_type, content_type

    async def put(
        self,
        notebook_id: str,
        source_id: str,
        filename: str,
        content_type: str,
        content: bytes,
    ) -> str:
        key = f"notebooks/{notebook_id}/sources/{source_id}/{filename}"
        metadata_key = f"{key}.metadata.json"
        metadata = {
            "metadataAttributes": {
                "notebook_id": {
                    "value": {"type": "STRING", "stringValue": notebook_id},
                    "includeForEmbedding": False,
                },
                "source_id": {
                    "value": {"type": "STRING", "stringValue": source_id},
                    "includeForEmbedding": False,
                },
            }
        }
        await asyncio.to_thread(
            self._client.put_object,
            Bucket=self._bucket,
            Key=key,
            Body=content,
            ContentLength=len(content),
            ContentType=content_type,
            ServerSideEncryption="AES256",
        )
        try:
            await asyncio.to_thread(
                self._client.put_object,
                Bucket=self._bucket,
                Key=metadata_key,
                Body=json.dumps(metadata).encode("utf-8"),
                ContentType="application/json",
                ServerSideEncryption="AES256",
            )
        except Exception:
            await asyncio.to_thread(
                self._client.delete_object, Bucket=self._bucket, Key=key
            )
            raise
        return key

    async def delete(self, object_key: str) -> None:
        await asyncio.to_thread(self._delete_versions, object_key)

    def _delete_versions(self, object_key: str) -> None:
        target_keys = {object_key, f"{object_key}.metadata.json"}
        paginator = self._client.get_paginator("list_object_versions")
        for key in target_keys:
            for page in paginator.paginate(Bucket=self._bucket, Prefix=key):
                versions = [
                    {"Key": item["Key"], "VersionId": item["VersionId"]}
                    for field in ("Versions", "DeleteMarkers")
                    for item in page.get(field, [])
                    if item.get("Key") == key
                ]
                if not versions:
                    continue
                response = self._client.delete_objects(
                    Bucket=self._bucket,
                    Delete={"Objects": versions, "Quiet": True},
                )
                errors = response.get("Errors", [])
                if errors:
                    raise RuntimeError(
                        "S3 could not delete all notebook source object versions: "
                        + ", ".join(
                            item.get("Code", "UnknownError") for item in errors
                        )
                    )

    @staticmethod
    def safe_filename(filename: str) -> str:
        name = filename.replace("\\", "/").rsplit("/", 1)[-1].strip()
        name = re.sub(r"[^A-Za-z0-9._ -]", "_", name)
        name = name.strip(" .")
        if not name or name in {".", ".."}:
            raise ValueError("A valid filename is required.")
        if len(name) > 180:
            suffix = PurePosixPath(name).suffix
            name = name[: 180 - len(suffix)] + suffix
        return name

    @staticmethod
    def _validate_file_signature(extension: str, content: bytes) -> None:
        signatures = {
            ".pdf": content.startswith(b"%PDF-"),
            ".jpg": content.startswith(b"\xff\xd8\xff"),
            ".jpeg": content.startswith(b"\xff\xd8\xff"),
            ".png": content.startswith(b"\x89PNG\r\n\x1a\n"),
            ".doc": content.startswith(bytes.fromhex("D0CF11E0A1B11AE1")),
            ".docx": content.startswith(b"PK\x03\x04"),
            ".xlsx": content.startswith(b"PK\x03\x04"),
            ".xls": content.startswith(bytes.fromhex("D0CF11E0A1B11AE1")),
        }
        valid = signatures.get(extension)
        if valid is False:
            raise ValueError("The file contents do not match the filename extension.")
        if extension in {".txt", ".md", ".html", ".csv"}:
            try:
                text = content.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise ValueError("Text files must use UTF-8 encoding.") from exc
            if "\x00" in text:
                raise ValueError("The text file contains unsupported binary data.")


class BedrockKnowledgeBaseService:
    def __init__(
        self,
        knowledge_base_id: str,
        s3_data_source_id: str,
        agent_client: BaseClient | None = None,
        runtime_client: BaseClient | None = None,
    ) -> None:
        if not knowledge_base_id or not s3_data_source_id:
            raise ValueError("Knowledge base and S3 data source IDs are required.")
        self._knowledge_base_id = knowledge_base_id
        region = get_aws_region()
        self._agent = agent_client or boto3.client(
            "bedrock-agent",
            region_name=region,
            config=Config(retries={"max_attempts": 5, "mode": "adaptive"}),
        )
        self._runtime = runtime_client or boto3.client(
            "bedrock-agent-runtime",
            region_name=region,
            config=Config(retries={"max_attempts": 5, "mode": "adaptive"}),
        )
        self._s3_data_source_id = s3_data_source_id

    @property
    def s3_data_source_id(self) -> str:
        return self._s3_data_source_id

    @classmethod
    def from_environment(cls) -> "BedrockKnowledgeBaseService | None":
        knowledge_base_id = os.getenv("BEDROCK_KNOWLEDGE_BASE_ID")
        s3_data_source_id = os.getenv("BEDROCK_S3_DATA_SOURCE_ID")
        if not knowledge_base_id and not s3_data_source_id:
            return None
        if not knowledge_base_id or not s3_data_source_id:
            raise RuntimeError(
                "Set both BEDROCK_KNOWLEDGE_BASE_ID and BEDROCK_S3_DATA_SOURCE_ID."
            )
        if not get_aws_region():
            raise RuntimeError(
                "AWS region is not configured for Bedrock Knowledge Bases."
            )
        return cls(knowledge_base_id, s3_data_source_id)

    async def start_s3_ingestion(self) -> str:
        response = await asyncio.to_thread(
            self._agent.start_ingestion_job,
            knowledgeBaseId=self._knowledge_base_id,
            dataSourceId=self._s3_data_source_id,
        )
        return response["ingestionJob"]["ingestionJobId"]

    async def get_ingestion_job(
        self, data_source_id: str, ingestion_job_id: str
    ) -> dict[str, Any]:
        response = await asyncio.to_thread(
            self._agent.get_ingestion_job,
            knowledgeBaseId=self._knowledge_base_id,
            dataSourceId=data_source_id,
            ingestionJobId=ingestion_job_id,
        )
        return response["ingestionJob"]

    async def create_web_data_source(self, source_id: str, url: str) -> str:
        await self._ensure_data_source_capacity()
        response = await asyncio.to_thread(
            self._agent.create_data_source,
            knowledgeBaseId=self._knowledge_base_id,
            clientToken=str(uuid.uuid4()),
            dataDeletionPolicy="DELETE",
            name=f"web-{source_id}",
            description="User-authorized notebook web source.",
            dataSourceConfiguration={
                "type": "MANAGED_KNOWLEDGE_BASE_CONNECTOR",
                "managedKnowledgeBaseConnectorConfiguration": {
                    "connectorParameters": {
                        "type": "WEB",
                        "version": "1",
                        "connectionConfiguration": {
                            "seedUrls": [url],
                            "authType": "NO_AUTH",
                        },
                        "crawlConfiguration": {
                            "crawlDepth": 0,
                            "maxLinksPerUrl": 1,
                            "syncScope": "PATH_SPECIFIC",
                            "crawlAttachments": False,
                        },
                    }
                },
            },
        )
        return response["dataSource"]["dataSourceId"]

    async def _ensure_data_source_capacity(self) -> None:
        token: str | None = None
        count = 0
        while True:
            request: dict[str, Any] = {
                "knowledgeBaseId": self._knowledge_base_id,
                "maxResults": 100,
            }
            if token:
                request["nextToken"] = token
            response = await asyncio.to_thread(
                self._agent.list_data_sources,
                **request,
            )
            count += len(response.get("dataSourceSummaries", []))
            if count >= 200:
                raise NotebookRagCapacityError(
                    "This Bedrock Knowledge Base has reached its 200 data-source "
                    "limit. Remove a web source or request a quota increase."
                )
            token = response.get("nextToken")
            if not token:
                return

    async def get_data_source(self, data_source_id: str) -> dict[str, Any]:
        response = await asyncio.to_thread(
            self._agent.get_data_source,
            knowledgeBaseId=self._knowledge_base_id,
            dataSourceId=data_source_id,
        )
        return response["dataSource"]

    async def start_data_source_ingestion(self, data_source_id: str) -> str:
        response = await asyncio.to_thread(
            self._agent.start_ingestion_job,
            knowledgeBaseId=self._knowledge_base_id,
            dataSourceId=data_source_id,
        )
        return response["ingestionJob"]["ingestionJobId"]

    async def delete_web_data_source(self, data_source_id: str) -> None:
        await asyncio.to_thread(
            self._agent.delete_data_source,
            knowledgeBaseId=self._knowledge_base_id,
            dataSourceId=data_source_id,
        )

    async def retrieve(
        self, query: str, notebook_id: str, *, web_sources: bool = False
    ) -> list[dict[str, Any]]:
        search_configuration: dict[str, Any] = {
            "numberOfResults": 20 if web_sources else 8,
        }
        if not web_sources:
            search_configuration["filter"] = {
                "equals": {"key": "notebook_id", "value": notebook_id}
            }
        response = await asyncio.to_thread(
            self._runtime.retrieve,
            knowledgeBaseId=self._knowledge_base_id,
            retrievalQuery={"text": query},
            retrievalConfiguration={
                "managedSearchConfiguration": search_configuration
            },
        )
        return response.get("retrievalResults", [])
