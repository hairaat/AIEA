from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models import Base

if TYPE_CHECKING:  # pragma: no cover
    from app.models.user import User
    from app.models.sync_schedule import SyncSchedule


class IngestionRun(Base):
    __tablename__ = "ingestion_runs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('success', 'partial', 'error')",
            name="ck_ingestion_runs_status_valid",
        ),
        CheckConstraint(
            "run_source IN ('manual', 'autosync')",
            name="ck_ingestion_runs_source_valid",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(length=16), nullable=False, default="success")
    ingested_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    important_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    draft_count_created: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    correlation_id: Mapped[Optional[str]] = mapped_column(String(length=64), nullable=True)
    run_source: Mapped[str] = mapped_column(String(length=16), nullable=False, default="manual")
    schedule_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("sync_schedules.id", ondelete="SET NULL"), nullable=True, index=True
    )
    duration_ms: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    user: Mapped["User"] = relationship("User", back_populates="ingestion_runs")
    schedule: Mapped[Optional["SyncSchedule"]] = relationship(
        "SyncSchedule",
        back_populates="ingestion_runs",
    )

    @property
    def is_finished(self) -> bool:
        return self.finished_at is not None
