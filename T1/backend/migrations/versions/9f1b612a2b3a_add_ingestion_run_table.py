"""add ingestion run table

Revision ID: 9f1b612a2b3a
Revises: 8b1db454b6d3
Create Date: 2025-12-13 22:10:00.000000
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "9f1b612a2b3a"
down_revision = "8b1db454b6d3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ingestion_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="success"),
        sa.Column("ingested_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("important_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("draft_count_created", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("correlation_id", sa.String(length=64), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
    )

    op.create_index(
        "ix_ingestion_runs_user_id_started_at_desc",
        "ingestion_runs",
        ["user_id", sa.text("started_at DESC")],
    )

    op.create_check_constraint(
        "ck_ingestion_runs_status_valid",
        "ingestion_runs",
        "status IN ('success', 'partial', 'error')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_ingestion_runs_status_valid", "ingestion_runs", type_="check")
    op.drop_index("ix_ingestion_runs_user_id_started_at_desc", table_name="ingestion_runs")
    op.drop_table("ingestion_runs")
