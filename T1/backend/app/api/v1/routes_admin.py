from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, EmailStr
from sqlalchemy import func, select

from app.api.deps import get_admin_user
from app.db.session import SessionLocal
from app.models.email_message import EmailMessage
from app.models.ingestion_run import IngestionRun
from app.models.user import User

router = APIRouter(prefix="/admin", tags=["admin"])


class AdminUserSummary(BaseModel):
    id: int
    email: EmailStr
    gmail_email: Optional[str]
    is_admin: bool
    total_emails: int
    important_emails: int
    last_sync_at: Optional[datetime]


class AdminUsersResponse(BaseModel):
    items: List[AdminUserSummary]
    total: int


class AdminIngestionRun(BaseModel):
    id: int
    user_id: int
    user_email: EmailStr
    run_source: str
    status: str
    started_at: Optional[datetime]
    finished_at: Optional[datetime]
    ingested_count: int
    important_count: int
    draft_count_created: int
    error_message: Optional[str]
    correlation_id: Optional[str]
    duration_ms: Optional[int]


class AdminIngestionRunsResponse(BaseModel):
    items: List[AdminIngestionRun]
    total: int
    limit: int
    offset: int


@router.get("/users", response_model=AdminUsersResponse)
def list_users_admin(current_user: User = Depends(get_admin_user)) -> AdminUsersResponse:
    del current_user  # used only to enforce admin guard

    with SessionLocal() as session:
        users = session.execute(select(User).order_by(User.id)).scalars().all()
        if not users:
            return AdminUsersResponse(items=[], total=0)

        user_ids = [user.id for user in users]

        email_counts = dict(
            session.execute(
                select(EmailMessage.user_id, func.count())
                .where(EmailMessage.user_id.in_(user_ids))
                .group_by(EmailMessage.user_id)
            ).all()
        )

        important_counts = dict(
            session.execute(
                select(EmailMessage.user_id, func.count())
                .where(
                    EmailMessage.user_id.in_(user_ids),
                    EmailMessage.is_important.is_(True),
                )
                .group_by(EmailMessage.user_id)
            ).all()
        )

        last_sync_times = dict(
            session.execute(
                select(IngestionRun.user_id, func.max(IngestionRun.finished_at))
                .where(IngestionRun.user_id.in_(user_ids))
                .group_by(IngestionRun.user_id)
            ).all()
        )

        summaries = [
            AdminUserSummary(
                id=user.id,
                email=EmailStr(user.email),
                gmail_email=user.gmail_email,
                is_admin=user.is_admin,
                total_emails=int(email_counts.get(user.id, 0)),
                important_emails=int(important_counts.get(user.id, 0)),
                last_sync_at=last_sync_times.get(user.id),
            )
            for user in users
        ]

        return AdminUsersResponse(items=summaries, total=len(summaries))


@router.get("/ingestion-runs", response_model=AdminIngestionRunsResponse)
def list_ingestion_runs_admin(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_admin_user),
) -> AdminIngestionRunsResponse:
    del current_user

    with SessionLocal() as session:
        total = session.execute(select(func.count()).select_from(IngestionRun)).scalar_one()

        stmt = (
            select(IngestionRun, User.email)
            .join(User, IngestionRun.user_id == User.id)
            .order_by(IngestionRun.started_at.desc(), IngestionRun.id.desc())
            .limit(limit)
            .offset(offset)
        )
        rows = session.execute(stmt).all()

        items = [
            AdminIngestionRun(
                id=run.id,
                user_id=run.user_id,
                user_email=EmailStr(email),
                run_source=run.run_source,
                status=run.status,
                started_at=run.started_at,
                finished_at=run.finished_at,
                ingested_count=run.ingested_count,
                important_count=run.important_count,
                draft_count_created=run.draft_count_created,
                error_message=run.error_message,
                correlation_id=run.correlation_id,
                duration_ms=run.duration_ms,
            )
            for run, email in rows
        ]

        return AdminIngestionRunsResponse(items=items, total=total, limit=limit, offset=offset)
