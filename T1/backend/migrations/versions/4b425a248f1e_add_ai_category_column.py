"""add ai category column

Revision ID: 4b425a248f1e
Revises: 6f30e656558d
Create Date: 2025-12-12 11:07:18.865961

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "4b425a248f1e"
down_revision = "6f30e656558d"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("email_messages", sa.Column("ai_category", sa.String(length=64), nullable=True))
    op.create_check_constraint(
        "ck_email_messages_ai_category_valid",
        "email_messages",
        "ai_category IS NULL OR ai_category IN ('action_required', 'awaiting_reply', 'auto_handled', 'triage')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_email_messages_ai_category_valid", "email_messages", type_="check")
    op.drop_column("email_messages", "ai_category")
