from datetime import datetime

from sqlalchemy import (
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

JSON_DOCUMENT = JSON().with_variant(JSONB(), "postgresql")


class Base(DeclarativeBase):
    pass


class ApplicationRecord(Base):
    __tablename__ = "applications"

    app_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    owner_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(100), nullable=False)
    app_spec: Mapped[dict] = mapped_column(JSON_DOCUMENT, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class AppStateRecord(Base):
    __tablename__ = "app_states"

    app_id: Mapped[str] = mapped_column(
        String(128),
        ForeignKey("applications.app_id", ondelete="CASCADE"),
        primary_key=True,
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    values: Mapped[dict] = mapped_column(JSON_DOCUMENT, nullable=False, default=dict)
    field_versions: Mapped[dict] = mapped_column(
        JSON_DOCUMENT, nullable=False, default=dict
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class StateEventRecord(Base):
    __tablename__ = "state_events"
    __table_args__ = (
        ForeignKeyConstraint(
            ["app_id"],
            ["app_states.app_id"],
            ondelete="CASCADE",
        ),
        Index("ix_state_events_app_created", "app_id", "created_at"),
    )

    app_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    path: Mapped[str] = mapped_column(String(128), nullable=False)
    base_version: Mapped[int] = mapped_column(Integer, nullable=False)
    source: Mapped[str] = mapped_column(String(16), nullable=False)
    value: Mapped[object] = mapped_column(JSON_DOCUMENT, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class MutationSnapshotRecord(Base):
    __tablename__ = "mutation_snapshots"
    __table_args__ = (
        ForeignKeyConstraint(
            ["app_id"],
            ["applications.app_id"],
            ondelete="CASCADE",
        ),
    )

    app_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    app_spec: Mapped[dict] = mapped_column(JSON_DOCUMENT, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class AgentRunRecord(Base):
    __tablename__ = "agent_runs"

    run_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    owner_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    app_id: Mapped[str | None] = mapped_column(
        String(128),
        ForeignKey("applications.app_id", ondelete="SET NULL"),
        nullable=True,
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    request: Mapped[dict] = mapped_column(JSON_DOCUMENT, nullable=False)
    result: Mapped[dict | None] = mapped_column(JSON_DOCUMENT, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class RuntimeDiagnosticRecord(Base):
    __tablename__ = "runtime_diagnostics"

    diagnostic_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    app_id: Mapped[str] = mapped_column(
        String(128),
        ForeignKey("applications.app_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    app_version: Mapped[int] = mapped_column(Integer, nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    message: Mapped[str] = mapped_column(String(4000), nullable=False)
    resolved: Mapped[bool] = mapped_column(nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class NotebookRecord(Base):
    __tablename__ = "notebooks"
    __table_args__ = (
        UniqueConstraint("notebook_id", "owner_id", name="uq_notebooks_id_owner"),
        Index("ix_notebooks_owner_created", "owner_id", "created_at"),
    )

    notebook_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    owner_id: Mapped[str] = mapped_column(String(255), nullable=False)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class NotebookSourceRecord(Base):
    __tablename__ = "notebook_sources"
    __table_args__ = (
        ForeignKeyConstraint(
            ["notebook_id", "owner_id"],
            ["notebooks.notebook_id", "notebooks.owner_id"],
            ondelete="CASCADE",
        ),
        Index("ix_notebook_sources_owner_notebook", "owner_id", "notebook_id"),
        Index("ix_notebook_sources_ingestion_job", "ingestion_job_id"),
    )

    source_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    notebook_id: Mapped[str] = mapped_column(String(36), nullable=False)
    owner_id: Mapped[str] = mapped_column(String(255), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    source_type: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    content_type: Mapped[str | None] = mapped_column(String(255), nullable=True)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    object_key: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    size_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    bedrock_data_source_id: Mapped[str | None] = mapped_column(
        String(128), nullable=True
    )
    ingestion_job_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    error_detail: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class NotebookChatMessageRecord(Base):
    __tablename__ = "notebook_chat_messages"
    __table_args__ = (
        ForeignKeyConstraint(
            ["notebook_id", "owner_id"],
            ["notebooks.notebook_id", "notebooks.owner_id"],
            ondelete="CASCADE",
        ),
        Index(
            "ix_notebook_chat_owner_notebook_created",
            "owner_id",
            "notebook_id",
            "created_at",
        ),
    )

    message_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    notebook_id: Mapped[str] = mapped_column(String(36), nullable=False)
    owner_id: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    citations: Mapped[list[dict]] = mapped_column(
        JSON_DOCUMENT, nullable=False, default=list
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class LocalSourceContentRecord(Base):
    __tablename__ = "local_source_contents"

    source_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("notebook_sources.source_id", ondelete="CASCADE"),
        primary_key=True,
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
