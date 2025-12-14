"""add reply metadata to email message

Revision ID: 31f6ac0a1c45
Revises: 448946e26087
Create Date: 2025-12-12 17:55:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "31f6ac0a1c45"
down_revision = "448946e26087"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "email_messages",
        sa.Column("gmail_thread_id", sa.String(length=255), nullable=True),
    )
    op.add_column(
        "email_messages",
        sa.Column("from_address", sa.String(length=512), nullable=True),
    )
    op.add_column(
        "email_messages",
        sa.Column("to_address", sa.String(length=512), nullable=True),
    )
    op.add_column(
        "email_messages",
        sa.Column("message_id", sa.String(length=512), nullable=True),
    )
    op.add_column(
        "email_messages",
        sa.Column("references_header", sa.Text(), nullable=True),
    )
    op.add_column(
        "email_messages",
        sa.Column("encrypted_body_text", sa.Text(), nullable=True),
    )
    op.add_column(
        "email_messages",
        sa.Column("encrypted_body_html", sa.Text(), nullable=True),
    )
    op.create_index(
        op.f("ix_email_messages_gmail_thread_id"),
        "email_messages",
        ["gmail_thread_id"],
    )

    # Backfill encrypted columns from existing plaintext values.
    bind = op.get_bind()
    metadata = sa.MetaData()
    email_messages = sa.Table(
        "email_messages",
        metadata,
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("body_text", sa.Text),
        sa.Column("body_html", sa.Text),
        sa.Column("encrypted_body_text", sa.Text),
        sa.Column("encrypted_body_html", sa.Text),
    )

    # Import within migration to avoid circular dependencies when Alembic loads config.
    from app.core.crypto import encrypt_large_text

    with bind.begin() as connection:
        rows = connection.execute(sa.select(email_messages.c.id, email_messages.c.body_text, email_messages.c.body_html))
        for row in rows:
            encrypted_text = encrypt_large_text(row.body_text)
            encrypted_html = encrypt_large_text(row.body_html)
            connection.execute(
                email_messages.update()
                .where(email_messages.c.id == row.id)
                .values(
                    encrypted_body_text=encrypted_text,
                    encrypted_body_html=encrypted_html,
                )
            )

    # Drop plaintext columns now that data is encrypted.
    op.drop_column("email_messages", "body_text")
    op.drop_column("email_messages", "body_html")


def downgrade() -> None:
    bind = op.get_bind()
    metadata = sa.MetaData()
    email_messages = sa.Table(
        "email_messages",
        metadata,
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("body_text", sa.Text),
        sa.Column("body_html", sa.Text),
        sa.Column("encrypted_body_text", sa.Text),
        sa.Column("encrypted_body_html", sa.Text),
    )

    op.add_column(
        "email_messages",
        sa.Column("body_text", sa.Text(), nullable=True),
    )
    op.add_column(
        "email_messages",
        sa.Column("body_html", sa.Text(), nullable=True),
    )

    # Import lazily to avoid issues when downgrading without encryption key.
    from app.core.crypto import decrypt_large_text

    with bind.begin() as connection:
        rows = connection.execute(sa.select(email_messages.c.id, email_messages.c.encrypted_body_text, email_messages.c.encrypted_body_html))
        for row in rows:
            decrypted_text = decrypt_large_text(row.encrypted_body_text)
            decrypted_html = decrypt_large_text(row.encrypted_body_html)
            connection.execute(
                email_messages.update()
                .where(email_messages.c.id == row.id)
                .values(
                    body_text=decrypted_text,
                    body_html=decrypted_html,
                )
            )

    op.drop_column("email_messages", "encrypted_body_html")
    op.drop_column("email_messages", "encrypted_body_text")
    op.drop_index(op.f("ix_email_messages_gmail_thread_id"), table_name="email_messages")
    op.drop_column("email_messages", "references_header")
    op.drop_column("email_messages", "message_id")
    op.drop_column("email_messages", "to_address")
    op.drop_column("email_messages", "from_address")
    op.drop_column("email_messages", "gmail_thread_id")
