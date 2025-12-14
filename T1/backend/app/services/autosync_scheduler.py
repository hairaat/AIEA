from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Iterable, List, Tuple

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import SessionLocal
from app.models.sync_schedule import SyncSchedule
from app.models.ingestion_run import IngestionRun
from app.models.user import User
from app.services.ingestion_lock_service import acquire_ingestion_lock, release_ingestion_lock
from app.services.ingestion_service import EmailIngestionService
from app.services.gmail_service import GmailAPIError, GmailNotLinkedError

logger = logging.getLogger(__name__)


class AutosyncScheduler:
    """Periodic Gmail autosync runner."""

    def __init__(self) -> None:
        self._task: asyncio.Task[None] | None = None
        self._stop_event = asyncio.Event()

    async def start(self) -> None:
        if self._task and not self._task.done():
            return
        self._stop_event.clear()
        self._task = asyncio.create_task(self._run_loop())
        logger.info(
            "Autosync scheduler started",
            extra={
                "poll_interval": settings.AUTOSYNC_POLL_SECONDS,
                "max_users_per_tick": settings.AUTOSYNC_MAX_USERS_PER_TICK,
            },
        )

    async def stop(self) -> None:
        if not self._task:
            return
        self._stop_event.set()
        self._task.cancel()
        try:
            await self._task
        except asyncio.CancelledError:
            pass
        finally:
            self._task = None
            logger.info("Autosync scheduler stopped")

    async def _run_loop(self) -> None:
        poll_interval = settings.AUTOSYNC_POLL_SECONDS
        while not self._stop_event.is_set():
            start = asyncio.get_running_loop().time()
            try:
                due = _fetch_due_schedules()
                for schedule_id, user_id in due:
                    await asyncio.to_thread(_process_schedule, schedule_id, user_id)
            except Exception:  # pragma: no cover - defensive logging
                logger.exception("Autosync scheduler tick failed")
            elapsed = asyncio.get_running_loop().time() - start
            sleep_for = max(0.0, poll_interval - elapsed)
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=sleep_for)
            except asyncio.TimeoutError:
                continue


def _fetch_due_schedules(limit: int | None = None) -> List[Tuple[int, int]]:
    """Return schedule/user ids that are due for syncing."""

    with SessionLocal() as session:
        return _gather_due_schedules(session, limit)


def _gather_due_schedules(session: Session, limit: int | None = None) -> List[Tuple[int, int]]:
    now = datetime.now(timezone.utc)
    due: List[Tuple[int, int]] = []
    remaining = limit or settings.AUTOSYNC_MAX_USERS_PER_TICK or 0

    stmt: Select[tuple[int, int, int, datetime | None, str | None]] = (
        select(
            SyncSchedule.id,
            SyncSchedule.user_id,
            SyncSchedule.frequency_minutes,
            SyncSchedule.last_scheduled_at,
            User.gmail_refresh_token,
        )
        .select_from(SyncSchedule)
        .join(User, User.id == SyncSchedule.user_id)
        .where(SyncSchedule.frequency_minutes > 0)
        .order_by(SyncSchedule.last_scheduled_at.asc().nullsfirst())
    )

    rows = session.execute(stmt).all()

    for schedule_id, user_id, frequency, last_scheduled_at, refresh_token in rows:
        if remaining and len(due) >= remaining:
            break
        if not refresh_token or frequency <= 0:
            continue
        if _should_skip_user(session, user_id):
            continue

        if last_scheduled_at is None:
            due.append((schedule_id, user_id))
            continue

        next_run = last_scheduled_at + timedelta(minutes=frequency)
        if next_run <= now:
            due.append((schedule_id, user_id))

    return due


def _should_skip_user(session: Session, user_id: int) -> bool:
    window = settings.AUTOSYNC_FAILURE_WINDOW
    if window <= 0:
        return False

    stmt: Select[tuple[str, str | None]] = (
        select(IngestionRun.status, IngestionRun.error_message)
        .where(
            IngestionRun.user_id == user_id,
            IngestionRun.run_source == "autosync",
        )
        .order_by(IngestionRun.started_at.desc())
        .limit(window)
    )
    runs = session.execute(stmt).all()
    if len(runs) < window:
        return False

    statuses = [status for status, _ in runs]
    if not all(status == "error" for status in statuses):
        return False

    error_messages = {error or "" for _, error in runs}
    return len(error_messages) == 1


def run_autosync_tick_once(session: Session) -> List[Tuple[int, int]]:
    """Execute a single autosync scheduler tick using the provided session."""

    due = _gather_due_schedules(session, limit=settings.AUTOSYNC_MAX_USERS_PER_TICK)
    for schedule_id, user_id in due:
        _process_schedule_in_session(session, schedule_id, user_id)
    return due


def _process_schedule(schedule_id: int, user_id: int) -> None:
    """Execute a sync for a given schedule if we can acquire the lock."""

    with SessionLocal() as session:
        _process_schedule_in_session(session, schedule_id, user_id)


def _process_schedule_in_session(session: Session, schedule_id: int, user_id: int) -> None:
    correlation_id = str(uuid.uuid4())
    scheduled_at = datetime.now(timezone.utc)

    schedule = session.get(SyncSchedule, schedule_id)
    if not schedule:
        logger.debug(
            "Skipping autosync; schedule not found",
            extra={"schedule_id": schedule_id, "user_id": user_id},
        )
        return

    user = session.get(User, user_id)
    if not user or not user.gmail_refresh_token:
        logger.debug(
            "Skipping autosync; user missing or Gmail not linked",
            extra={"schedule_id": schedule_id, "user_id": user_id},
        )
        return

    if not acquire_ingestion_lock(session, user_id, correlation_id=correlation_id):
        return

    ingestion_service = EmailIngestionService(db=session)

    try:
        logger.info(
            "Starting autosync run",
            extra={
                "user_id": user_id,
                "schedule_id": schedule_id,
                "correlation_id": correlation_id,
            },
        )

        ingested = 0
        classified = 0

        try:
            ingested, classified, run = ingestion_service.sync_user_mailbox(
                user,
                correlation_id=correlation_id,
                run_source="autosync",
                schedule=schedule,
            )
            logger.info(
                "Autosync run completed",
                extra={
                    "user_id": user_id,
                    "schedule_id": schedule_id,
                    "correlation_id": correlation_id,
                    "run_id": run.id,
                    "ingested": ingested,
                    "classified": classified,
                },
            )
        except GmailNotLinkedError:
            logger.info(
                "Autosync aborted; Gmail not linked",
                extra={
                    "user_id": user_id,
                    "schedule_id": schedule_id,
                    "correlation_id": correlation_id,
                },
            )
        except GmailAPIError as exc:
            logger.warning(
                "Autosync Gmail API error",
                extra={
                    "user_id": user_id,
                    "schedule_id": schedule_id,
                    "correlation_id": correlation_id,
                    "error_type": getattr(exc, "error_type", None),
                    "error": str(exc),
                },
            )
        except Exception:
            logger.exception(
                "Autosync run encountered unexpected error",
                extra={
                    "user_id": user_id,
                    "schedule_id": schedule_id,
                    "correlation_id": correlation_id,
                },
            )
    finally:
        try:
            refreshed_schedule = session.get(SyncSchedule, schedule_id)
            if refreshed_schedule:
                refreshed_schedule.last_scheduled_at = scheduled_at
                session.add(refreshed_schedule)
                session.commit()
        except Exception:
            session.rollback()
            logger.exception(
                "Failed to persist autosync schedule timestamp",
                extra={
                    "user_id": user_id,
                    "schedule_id": schedule_id,
                    "correlation_id": correlation_id,
                },
            )
        finally:
            release_ingestion_lock(session, user_id, correlation_id=correlation_id)

        session.commit()
