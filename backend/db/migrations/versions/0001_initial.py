"""Create application, state, mutation, run, and diagnostic tables."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

json_document = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    op.create_table(
        "applications",
        sa.Column("app_id", sa.String(length=128), nullable=False),
        sa.Column("owner_id", sa.String(length=255), nullable=False),
        sa.Column("title", sa.String(length=100), nullable=False),
        sa.Column("app_spec", json_document, nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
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
        sa.PrimaryKeyConstraint("app_id"),
    )
    op.create_index("ix_applications_owner_id", "applications", ["owner_id"])

    op.create_table(
        "app_states",
        sa.Column("app_id", sa.String(length=128), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("values", json_document, nullable=False),
        sa.Column("field_versions", json_document, nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["app_id"], ["applications.app_id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("app_id"),
    )

    op.create_table(
        "state_events",
        sa.Column("app_id", sa.String(length=128), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("path", sa.String(length=128), nullable=False),
        sa.Column("base_version", sa.Integer(), nullable=False),
        sa.Column("source", sa.String(length=16), nullable=False),
        sa.Column("value", json_document, nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["app_id"], ["app_states.app_id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("app_id", "version"),
    )
    op.create_index(
        "ix_state_events_app_created",
        "state_events",
        ["app_id", "created_at"],
    )

    op.create_table(
        "mutation_snapshots",
        sa.Column("app_id", sa.String(length=128), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("app_spec", json_document, nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["app_id"], ["applications.app_id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("app_id", "version"),
    )

    op.create_table(
        "agent_runs",
        sa.Column("run_id", sa.String(length=36), nullable=False),
        sa.Column("owner_id", sa.String(length=255), nullable=False),
        sa.Column("app_id", sa.String(length=128), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("request", json_document, nullable=False),
        sa.Column("result", json_document, nullable=True),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["app_id"], ["applications.app_id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("run_id"),
    )
    op.create_index("ix_agent_runs_owner_id", "agent_runs", ["owner_id"])
    op.create_index("ix_agent_runs_status", "agent_runs", ["status"])

    op.create_table(
        "runtime_diagnostics",
        sa.Column("diagnostic_id", sa.String(length=36), nullable=False),
        sa.Column("app_id", sa.String(length=128), nullable=False),
        sa.Column("app_version", sa.Integer(), nullable=False),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("message", sa.String(length=4000), nullable=False),
        sa.Column("resolved", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["app_id"], ["applications.app_id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("diagnostic_id"),
    )
    op.create_index(
        "ix_runtime_diagnostics_app_id",
        "runtime_diagnostics",
        ["app_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_runtime_diagnostics_app_id", table_name="runtime_diagnostics")
    op.drop_table("runtime_diagnostics")
    op.drop_index("ix_agent_runs_status", table_name="agent_runs")
    op.drop_index("ix_agent_runs_owner_id", table_name="agent_runs")
    op.drop_table("agent_runs")
    op.drop_table("mutation_snapshots")
    op.drop_index("ix_state_events_app_created", table_name="state_events")
    op.drop_table("state_events")
    op.drop_table("app_states")
    op.drop_index("ix_applications_owner_id", table_name="applications")
    op.drop_table("applications")
