import asyncio
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.db.models import (
    NotebookChatMessageRecord,
    NotebookRecord,
    NotebookSourceRecord,
)


@dataclass
class NotebookData:
    notebook_id: str
    owner_id: str
    title: str
    created_at: datetime
    updated_at: datetime


@dataclass
class NotebookSourceData:
    source_id: str
    notebook_id: str
    owner_id: str
    name: str
    source_type: str
    status: str
    content_type: str | None
    source_url: str | None
    object_key: str | None
    size_bytes: int | None
    bedrock_data_source_id: str | None
    ingestion_job_id: str | None
    error_detail: str | None
    created_at: datetime
    updated_at: datetime


@dataclass
class NotebookMessageData:
    message_id: str
    notebook_id: str
    owner_id: str
    role: str
    content: str
    citations: list[dict[str, str]]
    created_at: datetime


class NotebookRepository(Protocol):
    async def create_notebook(
        self, notebook_id: str, owner_id: str, title: str
    ) -> NotebookData: ...

    async def get_owned_notebook(
        self, notebook_id: str, owner_id: str
    ) -> NotebookData | None: ...

    async def list_owned_notebooks(
        self, owner_id: str, limit: int, offset: int
    ) -> list[NotebookData]: ...

    async def update_notebook(self, notebook: NotebookData) -> None: ...

    async def delete_notebook(
        self, notebook_id: str, owner_id: str
    ) -> None: ...

    async def create_source(self, source: NotebookSourceData) -> None: ...

    async def get_source(
        self, source_id: str, notebook_id: str, owner_id: str
    ) -> NotebookSourceData | None: ...

    async def list_sources(
        self, notebook_id: str, owner_id: str
    ) -> list[NotebookSourceData]: ...

    async def update_source(self, source: NotebookSourceData) -> None: ...

    async def delete_source(
        self, source_id: str, notebook_id: str, owner_id: str
    ) -> None: ...

    async def append_messages(self, messages: list[NotebookMessageData]) -> None: ...

    async def list_messages(
        self, notebook_id: str, owner_id: str, limit: int
    ) -> list[NotebookMessageData]: ...


class InMemoryNotebookRepository:
    def __init__(self) -> None:
        self._notebooks: dict[str, NotebookData] = {}
        self._sources: dict[str, NotebookSourceData] = {}
        self._messages: dict[str, list[NotebookMessageData]] = {}
        self._lock = asyncio.Lock()

    async def create_notebook(
        self, notebook_id: str, owner_id: str, title: str
    ) -> NotebookData:
        now = datetime.now(timezone.utc)
        notebook = NotebookData(notebook_id, owner_id, title, now, now)
        async with self._lock:
            self._notebooks[notebook_id] = notebook
            self._messages[notebook_id] = []
        return notebook

    async def get_owned_notebook(
        self, notebook_id: str, owner_id: str
    ) -> NotebookData | None:
        async with self._lock:
            notebook = self._notebooks.get(notebook_id)
            if notebook is None or notebook.owner_id != owner_id:
                return None
            return _copy_notebook(notebook)

    async def list_owned_notebooks(
        self, owner_id: str, limit: int, offset: int
    ) -> list[NotebookData]:
        async with self._lock:
            owned = sorted(
                (
                    notebook
                    for notebook in self._notebooks.values()
                    if notebook.owner_id == owner_id
                ),
                key=lambda notebook: notebook.updated_at,
                reverse=True,
            )
            return [_copy_notebook(item) for item in owned[offset : offset + limit]]

    async def update_notebook(self, notebook: NotebookData) -> None:
        async with self._lock:
            if notebook.notebook_id not in self._notebooks:
                raise KeyError("Notebook not found.")
            notebook.updated_at = datetime.now(timezone.utc)
            self._notebooks[notebook.notebook_id] = _copy_notebook(notebook)

    async def delete_notebook(self, notebook_id: str, owner_id: str) -> None:
        async with self._lock:
            notebook = self._notebooks.get(notebook_id)
            if notebook is None or notebook.owner_id != owner_id:
                raise KeyError("Notebook not found.")
            del self._notebooks[notebook_id]
            for sid in [
                k for k, v in self._sources.items() if v.notebook_id == notebook_id
            ]:
                del self._sources[sid]
            self._messages.pop((notebook_id, owner_id), None)

    async def create_source(self, source: NotebookSourceData) -> None:
        async with self._lock:
            notebook = self._notebooks.get(source.notebook_id)
            if notebook is None or notebook.owner_id != source.owner_id:
                raise KeyError("Notebook not found.")
            self._sources[source.source_id] = _copy_source(source)

    async def get_source(
        self, source_id: str, notebook_id: str, owner_id: str
    ) -> NotebookSourceData | None:
        async with self._lock:
            source = self._sources.get(source_id)
            if (
                source is None
                or source.notebook_id != notebook_id
                or source.owner_id != owner_id
            ):
                return None
            return _copy_source(source)

    async def list_sources(
        self, notebook_id: str, owner_id: str
    ) -> list[NotebookSourceData]:
        async with self._lock:
            return [
                _copy_source(source)
                for source in sorted(
                    self._sources.values(), key=lambda item: item.created_at
                )
                if source.notebook_id == notebook_id and source.owner_id == owner_id
            ]

    async def update_source(self, source: NotebookSourceData) -> None:
        async with self._lock:
            current = self._sources.get(source.source_id)
            if (
                current is None
                or current.notebook_id != source.notebook_id
                or current.owner_id != source.owner_id
            ):
                raise KeyError("Source not found.")
            source.updated_at = datetime.now(timezone.utc)
            self._sources[source.source_id] = _copy_source(source)

    async def delete_source(
        self, source_id: str, notebook_id: str, owner_id: str
    ) -> None:
        async with self._lock:
            source = self._sources.get(source_id)
            if (
                source is not None
                and source.notebook_id == notebook_id
                and source.owner_id == owner_id
            ):
                del self._sources[source_id]

    async def append_messages(self, messages: list[NotebookMessageData]) -> None:
        async with self._lock:
            for message in messages:
                notebook = self._notebooks.get(message.notebook_id)
                if notebook is None or notebook.owner_id != message.owner_id:
                    raise KeyError("Notebook not found.")
                self._messages[message.notebook_id].append(_copy_message(message))

    async def list_messages(
        self, notebook_id: str, owner_id: str, limit: int
    ) -> list[NotebookMessageData]:
        async with self._lock:
            notebook = self._notebooks.get(notebook_id)
            if notebook is None or notebook.owner_id != owner_id:
                return []
            return [
                _copy_message(message)
                for message in self._messages.get(notebook_id, [])[-limit:]
            ]


class SQLAlchemyNotebookRepository:
    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = sessions

    async def create_notebook(
        self, notebook_id: str, owner_id: str, title: str
    ) -> NotebookData:
        async with self._sessions() as session, session.begin():
            row = NotebookRecord(
                notebook_id=notebook_id,
                owner_id=owner_id,
                title=title,
            )
            session.add(row)
            await session.flush()
            return _notebook_data(row)

    async def get_owned_notebook(
        self, notebook_id: str, owner_id: str
    ) -> NotebookData | None:
        async with self._sessions() as session:
            row = await session.scalar(
                select(NotebookRecord).where(
                    NotebookRecord.notebook_id == notebook_id,
                    NotebookRecord.owner_id == owner_id,
                )
            )
            return None if row is None else _notebook_data(row)

    async def list_owned_notebooks(
        self, owner_id: str, limit: int, offset: int
    ) -> list[NotebookData]:
        async with self._sessions() as session:
            rows = (
                await session.scalars(
                    select(NotebookRecord)
                    .where(NotebookRecord.owner_id == owner_id)
                    .order_by(NotebookRecord.updated_at.desc())
                    .limit(limit)
                    .offset(offset)
                )
            ).all()
            return [_notebook_data(row) for row in rows]

    async def update_notebook(self, notebook: NotebookData) -> None:
        async with self._sessions() as session, session.begin():
            row = await session.scalar(
                select(NotebookRecord).where(
                    NotebookRecord.notebook_id == notebook.notebook_id,
                    NotebookRecord.owner_id == notebook.owner_id,
                )
            )
            if row is None:
                raise KeyError("Notebook not found.")
            row.title = notebook.title

    async def delete_notebook(self, notebook_id: str, owner_id: str) -> None:
        async with self._sessions() as session, session.begin():
            row = await session.scalar(
                select(NotebookRecord).where(
                    NotebookRecord.notebook_id == notebook_id,
                    NotebookRecord.owner_id == owner_id,
                )
            )
            if row is None:
                raise KeyError("Notebook not found.")
            await session.delete(row)

    async def create_source(self, source: NotebookSourceData) -> None:
        async with self._sessions() as session, session.begin():
            if await session.scalar(
                select(NotebookRecord.notebook_id).where(
                    NotebookRecord.notebook_id == source.notebook_id,
                    NotebookRecord.owner_id == source.owner_id,
                )
            ) is None:
                raise KeyError("Notebook not found.")
            session.add(
                NotebookSourceRecord(
                    source_id=source.source_id,
                    notebook_id=source.notebook_id,
                    owner_id=source.owner_id,
                    name=source.name,
                    source_type=source.source_type,
                    status=source.status,
                    content_type=source.content_type,
                    source_url=source.source_url,
                    object_key=source.object_key,
                    size_bytes=source.size_bytes,
                    bedrock_data_source_id=source.bedrock_data_source_id,
                    ingestion_job_id=source.ingestion_job_id,
                    error_detail=source.error_detail,
                )
            )

    async def get_source(
        self, source_id: str, notebook_id: str, owner_id: str
    ) -> NotebookSourceData | None:
        async with self._sessions() as session:
            row = await session.scalar(
                select(NotebookSourceRecord).where(
                    NotebookSourceRecord.source_id == source_id,
                    NotebookSourceRecord.notebook_id == notebook_id,
                    NotebookSourceRecord.owner_id == owner_id,
                )
            )
            return None if row is None else _source_data(row)

    async def list_sources(
        self, notebook_id: str, owner_id: str
    ) -> list[NotebookSourceData]:
        async with self._sessions() as session:
            rows = (
                await session.scalars(
                    select(NotebookSourceRecord)
                    .where(
                        NotebookSourceRecord.notebook_id == notebook_id,
                        NotebookSourceRecord.owner_id == owner_id,
                    )
                    .order_by(NotebookSourceRecord.created_at)
                )
            ).all()
            return [_source_data(row) for row in rows]

    async def update_source(self, source: NotebookSourceData) -> None:
        async with self._sessions() as session, session.begin():
            row = await session.scalar(
                select(NotebookSourceRecord).where(
                    NotebookSourceRecord.source_id == source.source_id,
                    NotebookSourceRecord.notebook_id == source.notebook_id,
                    NotebookSourceRecord.owner_id == source.owner_id,
                )
            )
            if row is None:
                raise KeyError("Source not found.")
            row.name = source.name
            row.status = source.status
            row.content_type = source.content_type
            row.source_url = source.source_url
            row.object_key = source.object_key
            row.size_bytes = source.size_bytes
            row.bedrock_data_source_id = source.bedrock_data_source_id
            row.ingestion_job_id = source.ingestion_job_id
            row.error_detail = source.error_detail

    async def delete_source(
        self, source_id: str, notebook_id: str, owner_id: str
    ) -> None:
        async with self._sessions() as session, session.begin():
            row = await session.scalar(
                select(NotebookSourceRecord).where(
                    NotebookSourceRecord.source_id == source_id,
                    NotebookSourceRecord.notebook_id == notebook_id,
                    NotebookSourceRecord.owner_id == owner_id,
                )
            )
            if row is not None:
                await session.delete(row)

    async def append_messages(self, messages: list[NotebookMessageData]) -> None:
        async with self._sessions() as session, session.begin():
            for message in messages:
                session.add(
                    NotebookChatMessageRecord(
                        message_id=message.message_id,
                        notebook_id=message.notebook_id,
                        owner_id=message.owner_id,
                        role=message.role,
                        content=message.content,
                        citations=message.citations,
                        created_at=message.created_at,
                    )
                )

    async def list_messages(
        self, notebook_id: str, owner_id: str, limit: int
    ) -> list[NotebookMessageData]:
        async with self._sessions() as session:
            rows = (
                await session.scalars(
                    select(NotebookChatMessageRecord)
                    .where(
                        NotebookChatMessageRecord.notebook_id == notebook_id,
                        NotebookChatMessageRecord.owner_id == owner_id,
                    )
                    .order_by(NotebookChatMessageRecord.created_at.desc())
                    .limit(limit)
                )
            ).all()
            return [_message_data(row) for row in reversed(rows)]


def _copy_notebook(notebook: NotebookData) -> NotebookData:
    return NotebookData(**vars(notebook))


def _copy_source(source: NotebookSourceData) -> NotebookSourceData:
    return NotebookSourceData(**vars(source))


def _copy_message(message: NotebookMessageData) -> NotebookMessageData:
    return NotebookMessageData(
        **{**vars(message), "citations": [dict(item) for item in message.citations]}
    )


def _notebook_data(row: NotebookRecord) -> NotebookData:
    return NotebookData(
        notebook_id=row.notebook_id,
        owner_id=row.owner_id,
        title=row.title,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _source_data(row: NotebookSourceRecord) -> NotebookSourceData:
    return NotebookSourceData(
        source_id=row.source_id,
        notebook_id=row.notebook_id,
        owner_id=row.owner_id,
        name=row.name,
        source_type=row.source_type,
        status=row.status,
        content_type=row.content_type,
        source_url=row.source_url,
        object_key=row.object_key,
        size_bytes=row.size_bytes,
        bedrock_data_source_id=row.bedrock_data_source_id,
        ingestion_job_id=row.ingestion_job_id,
        error_detail=row.error_detail,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _message_data(row: NotebookChatMessageRecord) -> NotebookMessageData:
    return NotebookMessageData(
        message_id=row.message_id,
        notebook_id=row.notebook_id,
        owner_id=row.owner_id,
        role=row.role,
        content=row.content,
        citations=[dict(item) for item in row.citations],
        created_at=row.created_at,
    )
