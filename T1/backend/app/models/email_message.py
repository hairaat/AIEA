from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Optional

import logging

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, JSON, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models import Base
from app.core.crypto import decrypt_large_text, encrypt_large_text, EncryptionError
from app.core.constants import EMAIL_CATEGORIES, IMPORTANT_EMAIL_CATEGORIES

if TYPE_CHECKING:  # pragma: no cover
    from app.models.email_draft import EmailDraft
    from app.models.user import User


logger = logging.getLogger(__name__)


class EmailMessage(Base):
    __tablename__ = "email_messages"
    __table_args__ = (
        CheckConstraint(
            "ai_category IS NULL OR ai_category IN (" + ", ".join(f"'{c}'" for c in EMAIL_CATEGORIES) + ")",
            name="ck_email_messages_ai_category_valid",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    gmail_message_id: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    subject: Mapped[str] = mapped_column(String(512), nullable=False)
    snippet: Mapped[str] = mapped_column(String(1024), nullable=False)
    encrypted_body_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    encrypted_body_html: Mapped[str | None] = mapped_column(Text, nullable=True)
    labels: Mapped[dict | list | None] = mapped_column(JSON, nullable=True)
    gmail_thread_id: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    from_address: Mapped[str | None] = mapped_column(String(512), nullable=True)
    to_address: Mapped[str | None] = mapped_column(String(512), nullable=True)
    message_id: Mapped[str | None] = mapped_column(String(512), nullable=True)
    references_header: Mapped[str | None] = mapped_column(Text, nullable=True)
    ai_category: Mapped[str | None] = mapped_column(String(64), nullable=True, doc="AI generated category for triage flows")
    is_important: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=func.false())
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    user: Mapped["User"] = relationship("User", back_populates="email_messages")
    drafts: Mapped[list["EmailDraft"]] = relationship(
        "EmailDraft",
        back_populates="email_message",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    @property
    def body_text(self) -> Optional[str]:
        if self.encrypted_body_text is None:
            return None
        try:
            return decrypt_large_text(self.encrypted_body_text)
        except EncryptionError as exc:
            logger.error("Failed to decrypt body_text for email %s: %s", self.id, exc)
            raise

    @body_text.setter
    def body_text(self, value: Optional[str]) -> None:
        try:
            self.encrypted_body_text = encrypt_large_text(value)
        except EncryptionError as exc:
            logger.error("Failed to encrypt body_text for email %s: %s", self.id, exc)
            raise

    @property
    def body_html(self) -> Optional[str]:
        if self.encrypted_body_html is None:
            return None
        try:
            return decrypt_large_text(self.encrypted_body_html)
        except EncryptionError as exc:
            logger.error("Failed to decrypt body_html for email %s: %s", self.id, exc)
            raise

    @body_html.setter
    def body_html(self, value: Optional[str]) -> None:
        try:
            self.encrypted_body_html = encrypt_large_text(value)
        except EncryptionError as exc:
            logger.error("Failed to encrypt body_html for email %s: %s", self.id, exc)
            raise

    # Helper methods used across services to emphasise encrypted access.
    def set_body_text(self, plaintext: Optional[str]) -> None:
        self.body_text = plaintext

    def get_body_text(self) -> Optional[str]:
        return self.body_text

    def set_body_html(self, plaintext: Optional[str]) -> None:
        self.body_html = plaintext

    def get_body_html(self) -> Optional[str]:
        return self.body_html

    def update_ai_category(self, category: Optional[str]) -> None:
        self.ai_category = category
        self.is_important = bool(category) and category in IMPORTANT_EMAIL_CATEGORIES
