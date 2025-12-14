from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import Boolean, DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models import Base

if TYPE_CHECKING:  # pragma: no cover
    from app.models.email_draft import EmailDraft
    from app.models.email_message import EmailMessage
    from app.models.ingestion_lock import IngestionLock
    from app.models.ingestion_run import IngestionRun
    from app.models.sync_schedule import SyncSchedule
    from app.models.audit_log import AuditLog


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    gmail_email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    gmail_refresh_token: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    is_admin: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=func.false(),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    email_messages: Mapped[list["EmailMessage"]] = relationship(
        "EmailMessage",
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    email_drafts: Mapped[list["EmailDraft"]] = relationship(
        "EmailDraft",
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    ingestion_runs: Mapped[list["IngestionRun"]] = relationship(
        "IngestionRun",
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    sync_schedule: Mapped[Optional["SyncSchedule"]] = relationship(
        "SyncSchedule",
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
        uselist=False,
    )
    ingestion_lock: Mapped[Optional["IngestionLock"]] = relationship(
        "IngestionLock",
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
        uselist=False,
    )
    audit_logs: Mapped[list["AuditLog"]] = relationship(
        "AuditLog",
        back_populates="user",
        passive_deletes=True,
    )
