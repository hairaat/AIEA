"""add sync schedule and ingestion lock support

Revision ID: 6c2fd9d3a8a4
Revises: 9f1b612a2b3a
Create Date: 2025-12-13 23:10:00.000000
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "6c2fd9d3a8a4"
down_revision = "9f1b612a2b3a"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "sync_schedules",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("frequency_minutes", sa.Integer(), nullable=False, server_default="15"),
        sa.Column("last_scheduled_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_sync_schedules_user_id",
        "sync_schedules",
        ["user_id"],
        unique=True,
    )
    op.create_check_constraint(
        "ck_sync_schedules_frequency_non_negative",
        "sync_schedules",
        "frequency_minutes >= 0",
    )

    op.create_table(
        "ingestion_locks",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("acquired_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("correlation_id", sa.String(length=64), nullable=False),
    )
    op.create_index(
        "ix_ingestion_locks_user_id",
        "ingestion_locks",
        ["user_id"],
        unique=True,
    )
    op.create_index(
        "ix_ingestion_locks_user_id_expires_at",
        "ingestion_locks",
        ["user_id", "expires_at"],
    )

    op.add_column(
        "ingestion_runs",
        sa.Column("run_source", sa.String(length=16), nullable=False, server_default="manual"),
    )
    op.add_column(
        "ingestion_runs",
        sa.Column("schedule_id", sa.Integer(), nullable=True),
    )
    op.create_index(
        "ix_ingestion_runs_schedule_id",
        "ingestion_runs",
        ["schedule_id"],
    )
    op.create_foreign_key(
        "fk_ingestion_runs_schedule_id",
        "ingestion_runs",
        "sync_schedules",
        ["schedule_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_check_constraint(
        "ck_ingestion_runs_source_valid",
        "ingestion_runs",
        "run_source IN ('manual', 'autosync')",
    )

    op.execute("UPDATE ingestion_runs SET run_source = 'manual' WHERE run_source IS NULL")


def downgrade() -> None:
    op.execute("UPDATE ingestion_runs SET run_source = NULL WHERE run_source = 'manual'")
    op.drop_constraint("ck_ingestion_runs_source_valid", "ingestion_runs", type_="check")
    op.drop_constraint("fk_ingestion_runs_schedule_id", "ingestion_runs", type_="foreignkey")
    op.drop_index("ix_ingestion_runs_schedule_id", table_name="ingestion_runs")
    op.drop_column("ingestion_runs", "schedule_id")
    op.drop_column("ingestion_runs", "run_source")

    op.drop_index("ix_ingestion_locks_user_id_expires_at", table_name="ingestion_locks")
    op.drop_index("ix_ingestion_locks_user_id", table_name="ingestion_locks")
    op.drop_table("ingestion_locks")

    op.drop_constraint("ck_sync_schedules_frequency_non_negative", "sync_schedules", type_="check")
    op.drop_index("ix_sync_schedules_user_id", table_name="sync_schedules")
    op.drop_table("sync_schedules")
