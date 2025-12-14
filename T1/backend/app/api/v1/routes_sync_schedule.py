from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import settings
from app.db.session import get_db
from app.models.sync_schedule import SyncSchedule
from app.models.user import User

router = APIRouter(prefix="/me", tags=["sync-schedule"])


class SyncScheduleResponse(BaseModel):
    enabled: bool
    frequency_minutes: int
    last_scheduled_at: Optional[datetime]
    next_run_at: Optional[datetime]


class SyncScheduleUpdateRequest(BaseModel):
    enabled: bool = Field(..., description="Whether autosync should run")
    frequency_minutes: Optional[int] = Field(
        default=None,
        description="Desired autosync interval in minutes (ignored when disabled)",
    )


def _load_schedule(db: Session, user_id: int) -> Optional[SyncSchedule]:
    stmt = select(SyncSchedule).where(SyncSchedule.user_id == user_id)
    return db.execute(stmt).scalars().first()


@router.get("/sync-schedule", response_model=SyncScheduleResponse)
def get_sync_schedule(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> SyncScheduleResponse:
    schedule = _load_schedule(db, current_user.id)
    if schedule:
        frequency = schedule.frequency_minutes
        enabled = frequency > 0
        next_run = None
        if enabled and schedule.last_scheduled_at:
            next_run = schedule.last_scheduled_at + timedelta(minutes=frequency)
        return SyncScheduleResponse(
            enabled=enabled,
            frequency_minutes=frequency if enabled else settings.AUTOSYNC_DEFAULT_FREQUENCY_MINUTES,
            last_scheduled_at=schedule.last_scheduled_at,
            next_run_at=next_run,
        )

    return SyncScheduleResponse(
        enabled=False,
        frequency_minutes=settings.AUTOSYNC_DEFAULT_FREQUENCY_MINUTES,
        last_scheduled_at=None,
        next_run_at=None,
    )


@router.put("/sync-schedule", response_model=SyncScheduleResponse)
def update_sync_schedule(
    payload: SyncScheduleUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> SyncScheduleResponse:
    schedule = _load_schedule(db, current_user.id)

    if not payload.enabled:
        frequency = 0
    else:
        frequency = payload.frequency_minutes or settings.AUTOSYNC_DEFAULT_FREQUENCY_MINUTES
        min_freq = settings.AUTOSYNC_MIN_FREQUENCY_MINUTES
        max_freq = settings.AUTOSYNC_MAX_FREQUENCY_MINUTES
        if frequency < min_freq or frequency > max_freq:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"frequency_minutes must be between {min_freq} and {max_freq}",
            )

    now = datetime.now(timezone.utc)

    if schedule is None:
        schedule = SyncSchedule(
            user_id=current_user.id,
            frequency_minutes=frequency,
            last_scheduled_at=None if frequency > 0 else now,
        )
        db.add(schedule)
    else:
        schedule.frequency_minutes = frequency
        if frequency > 0:
            # Reset last_scheduled_at so the scheduler runs immediately on next poll
            schedule.last_scheduled_at = None
        elif schedule.last_scheduled_at is None:
            schedule.last_scheduled_at = now

    db.commit()
    db.refresh(schedule)

    enabled = schedule.frequency_minutes > 0
    frequency_for_response = (
        schedule.frequency_minutes if enabled else settings.AUTOSYNC_DEFAULT_FREQUENCY_MINUTES
    )
    next_run = None
    if enabled and schedule.last_scheduled_at:
        next_run = schedule.last_scheduled_at + timedelta(minutes=schedule.frequency_minutes)

    return SyncScheduleResponse(
        enabled=enabled,
        frequency_minutes=frequency_for_response,
        last_scheduled_at=schedule.last_scheduled_at,
        next_run_at=next_run,
    )
