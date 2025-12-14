from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.ingestion_lock import IngestionLock

logger = logging.getLogger(__name__)

LOCK_TTL_SECONDS = settings.AUTOSYNC_LOCK_TTL_SECONDS


def acquire_ingestion_lock(
    db: Session,
    user_id: int,
    *,
    correlation_id: str,
    ttl_seconds: int = LOCK_TTL_SECONDS,
) -> bool:
    """Attempt to acquire an ingestion lock for the user.

    Returns ``True`` when the lock is acquired. If another process already holds an
    unexpired lock, returns ``False`` without raising.
    """

    while True:
        now = datetime.now(timezone.utc)
        expires_at = now + timedelta(seconds=ttl_seconds)

        lock = IngestionLock(
            user_id=user_id,
            acquired_at=now,
            expires_at=expires_at,
            correlation_id=correlation_id,
        )
        db.add(lock)
        try:
            db.commit()
            logger.debug(
                "Acquired ingestion lock",
                extra={"user_id": user_id, "correlation_id": correlation_id},
            )
            return True
        except IntegrityError:
            db.rollback()

            existing = (
                db.execute(select(IngestionLock).where(IngestionLock.user_id == user_id))
                .scalars()
                .first()
            )
            if not existing:
                # Retry immediately if another request released the lock.
                continue

            if existing.expires_at <= now:
                logger.warning(
                    "Found expired ingestion lock; removing",
                    extra={
                        "user_id": user_id,
                        "correlation_id": existing.correlation_id,
                        "expired_at": existing.expires_at.isoformat(),
                    },
                )
                db.delete(existing)
                db.commit()
                continue

            logger.info(
                "Another ingestion lock is currently active",
                extra={
                    "user_id": user_id,
                    "correlation_id": existing.correlation_id,
                    "held_until": existing.expires_at.isoformat(),
                },
            )
            return False


def release_ingestion_lock(db: Session, user_id: int, *, correlation_id: str) -> None:
    """Release the ingestion lock for the user if this run holds it."""

    lock = (
        db.execute(select(IngestionLock).where(IngestionLock.user_id == user_id))
        .scalars()
        .first()
    )
    if not lock:
        return

    now = datetime.now(timezone.utc)
    if lock.correlation_id != correlation_id and lock.expires_at > now:
        # Lock belongs to another run; do not remove.
        logger.debug(
            "Skipping release for lock owned by another run",
            extra={
                "user_id": user_id,
                "existing_correlation_id": lock.correlation_id,
                "requested_correlation_id": correlation_id,
            },
        )
        return

    db.delete(lock)
    db.commit()
    logger.debug(
        "Released ingestion lock",
        extra={"user_id": user_id, "correlation_id": correlation_id},
    )


def get_active_ingestion_lock(db: Session, user_id: int) -> Optional[IngestionLock]:
    """Return the currently active lock for the user, if present and unexpired."""

    lock = (
        db.execute(select(IngestionLock).where(IngestionLock.user_id == user_id))
        .scalars()
        .first()
    )
    if not lock:
        return None

    if lock.expires_at <= datetime.now(timezone.utc):
        return None

    return lock
