"""add gmail fields to user

Revision ID: 448946e26087
Revises: 4b425a248f1e
Create Date: 2025-12-12 13:52:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "448946e26087"
down_revision = "4b425a248f1e"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("gmail_email", sa.String(length=255), nullable=True))
    op.add_column(
        "users",
        sa.Column("gmail_refresh_token", sa.String(length=512), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("users", "gmail_refresh_token")
    op.drop_column("users", "gmail_email")
