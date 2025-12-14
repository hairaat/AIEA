"""add is_important flag and update categories

Revision ID: 8b1db454b6d3
Revises: 31f6ac0a1c45
Create Date: 2025-12-12 18:15:00.000000
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "8b1db454b6d3"
down_revision = "31f6ac0a1c45"
branch_labels = None
depends_on = None

NEW_CATEGORIES = ("INVOICE", "CUSTOMER_SUPPORT", "LEAD", "ADMIN", "PERSONAL")
IMPORTANT_CATEGORIES = ("INVOICE", "CUSTOMER_SUPPORT", "LEAD")
OLD_CATEGORIES = ("action_required", "awaiting_reply", "auto_handled", "triage")


def upgrade() -> None:
    op.add_column(
        "email_messages",
        sa.Column("is_important", sa.Boolean(), nullable=False, server_default=sa.false()),
    )

    # Normalise any historical categories that are no longer valid.
    allowed_list = ", ".join(f"'{c}'" for c in NEW_CATEGORIES)
    op.execute(
        f"""
        UPDATE email_messages
        SET ai_category = 'ADMIN'
        WHERE ai_category IS NOT NULL
          AND ai_category NOT IN ({allowed_list})
        """
    )

    important_list = ", ".join(f"'{c}'" for c in IMPORTANT_CATEGORIES)
    op.execute(
        f"""
        UPDATE email_messages
        SET is_important = TRUE
        WHERE ai_category IN ({important_list})
        """
    )

    op.drop_constraint("ck_email_messages_ai_category_valid", "email_messages", type_="check")
    op.create_check_constraint(
        "ck_email_messages_ai_category_valid",
        "email_messages",
        "ai_category IS NULL OR ai_category IN (" + allowed_list + ")",
    )

    # Remove the temporary server default so future inserts follow application defaults.
    op.alter_column("email_messages", "is_important", server_default=None)


def downgrade() -> None:
    # Map new categories back to their closest legacy equivalents before restoring the old constraint.
    op.execute(
        """
        UPDATE email_messages
        SET ai_category = CASE
            WHEN ai_category = 'INVOICE' THEN 'action_required'
            WHEN ai_category = 'CUSTOMER_SUPPORT' THEN 'awaiting_reply'
            WHEN ai_category = 'LEAD' THEN 'action_required'
            WHEN ai_category = 'ADMIN' THEN 'auto_handled'
            WHEN ai_category = 'PERSONAL' THEN 'triage'
            ELSE ai_category
        END
        WHERE ai_category IS NOT NULL
        """
    )

    op.drop_constraint("ck_email_messages_ai_category_valid", "email_messages", type_="check")
    op.create_check_constraint(
        "ck_email_messages_ai_category_valid",
        "email_messages",
        "ai_category IS NULL OR ai_category IN ('action_required', 'awaiting_reply', 'auto_handled', 'triage')",
    )

    op.drop_column("email_messages", "is_important")
