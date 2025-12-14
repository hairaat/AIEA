"""add is_admin flag to users

Revision ID: a1f4c3b2d5e6
Revises: c2c2b6b7e3f0
Create Date: 2025-12-14 14:05:00.000000
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "a1f4c3b2d5e6"
down_revision = "c2c2b6b7e3f0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("is_admin", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.alter_column("users", "is_admin", server_default=None)


def downgrade() -> None:
    op.drop_column("users", "is_admin")
