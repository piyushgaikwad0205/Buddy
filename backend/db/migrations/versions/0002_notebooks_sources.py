"""Add notebooks, sources, and notebook chat history."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0002_notebooks_sources"
down_revision: Union[str, None] = "0001_initial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

json_document = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    op.create_table(
        "notebooks",
        sa.Column("notebook_id", sa.String(length=36), nullable=False),
        sa.Column("owner_id", sa.String(length=255), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("notebook_id"),
        sa.UniqueConstraint("notebook_id", "owner_id", name="uq_notebooks_id_owner"),
    )
    op.create_index(
        "ix_notebooks_owner_created", "notebooks", ["owner_id", "created_at"]
    )

    op.create_table(
        "notebook_sources",
        sa.Column("source_id", sa.String(length=36), nullable=False),
        sa.Column("notebook_id", sa.String(length=36), nullable=False),
        sa.Column("owner_id", sa.String(length=255), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("source_type", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("content_type", sa.String(length=255), nullable=True),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column("object_key", sa.String(length=1024), nullable=True),
        sa.Column("size_bytes", sa.Integer(), nullable=True),
        sa.Column("bedrock_data_source_id", sa.String(length=128), nullable=True),
        sa.Column("ingestion_job_id", sa.String(length=128), nullable=True),
        sa.Column("error_detail", sa.String(length=1000), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["notebook_id", "owner_id"],
            ["notebooks.notebook_id", "notebooks.owner_id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("source_id"),
    )
    op.create_index(
        "ix_notebook_sources_status", "notebook_sources", ["status"]
    )
    op.create_index(
        "ix_notebook_sources_owner_notebook",
        "notebook_sources",
        ["owner_id", "notebook_id"],
    )
    op.create_index(
        "ix_notebook_sources_ingestion_job",
        "notebook_sources",
        ["ingestion_job_id"],
    )

    op.create_table(
        "notebook_chat_messages",
        sa.Column("message_id", sa.String(length=36), nullable=False),
        sa.Column("notebook_id", sa.String(length=36), nullable=False),
        sa.Column("owner_id", sa.String(length=255), nullable=False),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("citations", json_document, nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["notebook_id", "owner_id"],
            ["notebooks.notebook_id", "notebooks.owner_id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("message_id"),
    )
    op.create_index(
        "ix_notebook_chat_owner_notebook_created",
        "notebook_chat_messages",
        ["owner_id", "notebook_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_notebook_chat_owner_notebook_created",
        table_name="notebook_chat_messages",
    )
    op.drop_table("notebook_chat_messages")
    op.drop_index(
        "ix_notebook_sources_ingestion_job", table_name="notebook_sources"
    )
    op.drop_index(
        "ix_notebook_sources_owner_notebook", table_name="notebook_sources"
    )
    op.drop_index("ix_notebook_sources_status", table_name="notebook_sources")
    op.drop_table("notebook_sources")
    op.drop_index("ix_notebooks_owner_created", table_name="notebooks")
    op.drop_table("notebooks")
