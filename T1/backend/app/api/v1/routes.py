from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import func, text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings
from app.db.session import SessionLocal
from app.api.deps import get_current_user
from app.core.constants import EMAIL_CATEGORIES
from app.models.email_message import EmailMessage
from app.models.email_draft import EmailDraft
from app.models.user import User

router = APIRouter()


@router.get("/health", tags=["health"])
def health_check() -> dict[str, str]:
    """Return service health with database status and version."""

    db_status = "ok"
    try:
        with SessionLocal() as session:
            session.execute(text("SELECT 1"))
    except SQLAlchemyError:
        db_status = "error"

    return {
        "status": "ok",
        "db": db_status,
        "version": settings.APP_VERSION,
    }


@router.get("/me/stats", tags=["stats"])
def me_stats(current_user: User = Depends(get_current_user)) -> dict[str, object]:
    """Return per-user activity metrics for dashboard consumption."""

    category_counts = {category.lower(): 0 for category in EMAIL_CATEGORIES}
    now = datetime.now(timezone.utc)
    since = now - timedelta(hours=24)

    with SessionLocal() as session:
        total_emails = session.scalar(
            select(func.count()).where(EmailMessage.user_id == current_user.id)
        ) or 0

        rows = session.execute(
            select(EmailMessage.ai_category, func.count())
            .where(EmailMessage.user_id == current_user.id)
            .group_by(EmailMessage.ai_category)
        )
        for ai_category, count in rows:
            if ai_category and ai_category.upper() in EMAIL_CATEGORIES:
                category_counts[ai_category.lower()] += count
            else:
                category_counts["admin"] += count

        important_count = session.scalar(
            select(func.count()).where(
                EmailMessage.user_id == current_user.id,
                EmailMessage.is_important.is_(True),
            )
        ) or 0

        recent_count = session.scalar(
            select(func.count()).where(
                EmailMessage.user_id == current_user.id,
                EmailMessage.received_at >= since,
            )
        ) or 0

        draft_count = session.scalar(
            select(func.count()).where(EmailDraft.user_id == current_user.id)
        ) or 0

    return {
        "total_emails": total_emails,
        "emails_by_category": category_counts,
        "draft_count": draft_count,
        "emails_last_24h": recent_count,
        "important_count": important_count,
    }
