from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.models.ingestion_lock import IngestionLock
from app.models.ingestion_run import IngestionRun
from app.models.sync_schedule import SyncSchedule
from app.models.user import User
from app.services import autosync_scheduler
from app.services.autosync_scheduler import run_autosync_tick_once
from app.services.ingestion_lock_service import acquire_ingestion_lock, release_ingestion_lock


def _now() -> datetime:
    return datetime.now(timezone.utc)


def test_ingestion_lock_acquire_and_expiry(db_session) -> None:
    user = User(email="lock@example.com", hashed_password="irrelevant")
    db_session.add(user)
    db_session.commit()

    # Initial acquisition succeeds
    acquired = acquire_ingestion_lock(db_session, user.id, correlation_id="run-1")
    assert acquired

    # Second acquisition while lock is active should fail
    assert not acquire_ingestion_lock(db_session, user.id, correlation_id="run-2")

    # Expire the existing lock and retry
    lock = db_session.execute(
        select(IngestionLock).where(IngestionLock.user_id == user.id)
    ).scalar_one()
    lock.expires_at = _now() - timedelta(seconds=1)
    db_session.add(lock)
    db_session.commit()

    assert acquire_ingestion_lock(db_session, user.id, correlation_id="run-3")

    release_ingestion_lock(db_session, user.id, correlation_id="run-3")
    remaining = db_session.execute(
        select(IngestionLock).where(IngestionLock.user_id == user.id)
    ).first()
    assert remaining is None


def test_gather_due_schedules_skips_repeated_failures(db_session, monkeypatch) -> None:
    # Ensure failure window is 3 and max users per tick is sufficient for the test
    monkeypatch.setattr(autosync_scheduler.settings, "AUTOSYNC_FAILURE_WINDOW", 3)
    monkeypatch.setattr(autosync_scheduler.settings, "AUTOSYNC_MAX_USERS_PER_TICK", 10)

    now = _now()

    healthy_user = User(
        email="healthy@example.com",
        hashed_password="pw",
        gmail_refresh_token="token",
    )
    unhealthy_user = User(
        email="failing@example.com",
        hashed_password="pw",
        gmail_refresh_token="token",
    )
    db_session.add_all([healthy_user, unhealthy_user])
    db_session.commit()

    healthy_schedule = SyncSchedule(
        user_id=healthy_user.id,
        frequency_minutes=5,
        last_scheduled_at=now - timedelta(minutes=10),
    )
    unhealthy_schedule = SyncSchedule(
        user_id=unhealthy_user.id,
        frequency_minutes=5,
        last_scheduled_at=now - timedelta(minutes=10),
    )
    db_session.add_all([healthy_schedule, unhealthy_schedule])
    db_session.commit()

    # Seed three consecutive autosync errors for the unhealthy user
    for offset in range(3):
        run = IngestionRun(
            user_id=unhealthy_user.id,
            started_at=now - timedelta(minutes=offset),
            status="error",
            run_source="autosync",
            error_message="gmail_transient_error",
        )
        db_session.add(run)
    db_session.commit()

    due = autosync_scheduler._gather_due_schedules(db_session)

    assert (healthy_schedule.id, healthy_user.id) in due
    assert (unhealthy_schedule.id, unhealthy_user.id) not in due


def test_run_autosync_tick_once_executes_sync(db_session, monkeypatch) -> None:
    # Use a stub ingestion service to avoid hitting external dependencies
    class StubIngestionService:
        def __init__(self, db, *_, **__):
            self._db = db

        def sync_user_mailbox(self, user, *, correlation_id, run_source, schedule):
            run = IngestionRun(
                user_id=user.id,
                started_at=_now(),
                status="success",
                correlation_id=correlation_id,
                run_source=run_source,
                schedule_id=schedule.id if schedule else None,
            )
            self._db.add(run)
            self._db.commit()
            self._db.refresh(run)
            return 1, 1, run

    monkeypatch.setattr(autosync_scheduler, "EmailIngestionService", StubIngestionService)
    monkeypatch.setattr(autosync_scheduler.settings, "AUTOSYNC_MAX_USERS_PER_TICK", 5)

    user = User(email="autosync@example.com", hashed_password="pw", gmail_refresh_token="token")
    db_session.add(user)
    db_session.commit()

    schedule = SyncSchedule(user_id=user.id, frequency_minutes=5, last_scheduled_at=None)
    db_session.add(schedule)
    db_session.commit()

    due = run_autosync_tick_once(db_session)
    assert due == [(schedule.id, user.id)]

    runs = db_session.execute(
        select(IngestionRun).where(IngestionRun.user_id == user.id)
    ).scalars().all()
    assert len(runs) == 1
    run = runs[0]
    assert run.run_source == "autosync"
    assert run.schedule_id == schedule.id

    db_session.refresh(schedule)
    assert schedule.last_scheduled_at is not None

    remaining_lock = db_session.execute(
        select(IngestionLock).where(IngestionLock.user_id == user.id)
    ).first()
    assert remaining_lock is None
