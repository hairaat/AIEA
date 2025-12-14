from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

from app.api.deps import get_current_user
from app.core.constants import EMAIL_CATEGORIES
from app.db.session import SessionLocal
from app.models.email_message import EmailMessage
from app.models.user import User

router = APIRouter(prefix="/threads", tags=["threads"])


class ThreadPreviewLatestMessage(BaseModel):
    id: int
    subject: str
    snippet: str
    ai_category: Optional[str]
    is_important: bool
    received_at: datetime


class ThreadListItem(BaseModel):
    thread_id: str
    latest_message: ThreadPreviewLatestMessage
    message_count: int
    categories: list[str]
    has_important: bool


class ThreadMessage(BaseModel):
    id: int
    subject: str
    snippet: str
    body_text: Optional[str]
    body_html: Optional[str]
    ai_category: Optional[str]
    is_important: bool
    received_at: datetime
    from_address: Optional[str]
    to_address: Optional[str]

    class Config:
        from_attributes = True


class ThreadDetailResponse(BaseModel):
    thread_id: str
    messages: list[ThreadMessage]
    categories: list[str]
    has_important: bool


@router.get("", response_model=list[ThreadListItem])
def list_threads(
    category: Optional[str] = Query(default=None, description="Filter threads containing this AI category"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
) -> list[ThreadListItem]:
    normalized_category: Optional[str] = None
    if category:
        candidate = category.upper()
        if candidate not in EMAIL_CATEGORIES:
            raise HTTPException(status_code=400, detail="Unknown category")
        normalized_category = candidate

    try:
        with SessionLocal() as session:
            filters = [
                EmailMessage.user_id == current_user.id,
                EmailMessage.gmail_thread_id.isnot(None),
            ]

            if normalized_category:
                category_threads_subq = (
                    select(EmailMessage.gmail_thread_id)
                    .where(
                        EmailMessage.user_id == current_user.id,
                        EmailMessage.gmail_thread_id.isnot(None),
                        EmailMessage.ai_category == normalized_category,
                    )
                    .distinct()
                )
                filters.append(EmailMessage.gmail_thread_id.in_(category_threads_subq))

            latest_messages_subq = (
                select(
                    EmailMessage.gmail_thread_id.label("thread_id"),
                    EmailMessage.id.label("message_id"),
                    EmailMessage.subject.label("subject"),
                    EmailMessage.snippet.label("snippet"),
                    EmailMessage.ai_category.label("ai_category"),
                    EmailMessage.is_important.label("is_important"),
                    EmailMessage.received_at.label("received_at"),
                    func.row_number()
                    .over(
                        partition_by=EmailMessage.gmail_thread_id,
                        order_by=(EmailMessage.received_at.desc(), EmailMessage.id.desc()),
                    )
                    .label("row_number"),
                )
                .where(*filters)
            ).subquery()

            counts_subq = (
                select(
                    EmailMessage.gmail_thread_id.label("thread_id"),
                    func.count(EmailMessage.id).label("message_count"),
                )
                .where(*filters)
                .group_by(EmailMessage.gmail_thread_id)
            ).subquery()

            stmt = (
                select(
                    latest_messages_subq.c.thread_id,
                    latest_messages_subq.c.message_id,
                    latest_messages_subq.c.subject,
                    latest_messages_subq.c.snippet,
                    latest_messages_subq.c.ai_category,
                    latest_messages_subq.c.is_important,
                    latest_messages_subq.c.received_at,
                    counts_subq.c.message_count,
                )
                .join(counts_subq, counts_subq.c.thread_id == latest_messages_subq.c.thread_id)
                .where(latest_messages_subq.c.row_number == 1)
                .order_by(latest_messages_subq.c.received_at.desc(), latest_messages_subq.c.message_id.desc())
                .limit(limit)
                .offset(offset)
            )

            rows = session.execute(stmt).all()
            if not rows:
                return []

            thread_ids = [row.thread_id for row in rows]

            categories_stmt = (
                select(
                    EmailMessage.gmail_thread_id,
                    EmailMessage.ai_category,
                    EmailMessage.is_important,
                )
                .where(
                    EmailMessage.user_id == current_user.id,
                    EmailMessage.gmail_thread_id.in_(thread_ids),
                )
            )
            category_rows = session.execute(categories_stmt).all()

            categories_map: dict[str, set[str]] = defaultdict(set)
            importance_map: dict[str, bool] = {thread_id: False for thread_id in thread_ids}

            for thread_id, ai_category, is_important in category_rows:
                if ai_category:
                    categories_map[thread_id].add(ai_category)
                if is_important:
                    importance_map[thread_id] = True

            response: list[ThreadListItem] = []
            for row in rows:
                latest_message = ThreadPreviewLatestMessage(
                    id=row.message_id,
                    subject=row.subject,
                    snippet=row.snippet,
                    ai_category=row.ai_category,
                    is_important=row.is_important,
                    received_at=row.received_at,
                )
                response.append(
                    ThreadListItem(
                        thread_id=row.thread_id,
                        latest_message=latest_message,
                        message_count=row.message_count,
                        categories=sorted(categories_map[row.thread_id]),
                        has_important=importance_map[row.thread_id],
                    )
                )

            return response
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=500, detail="Database unavailable") from exc


@router.get("/{thread_id}", response_model=ThreadDetailResponse)
def get_thread_detail(
    thread_id: str,
    current_user: User = Depends(get_current_user),
) -> ThreadDetailResponse:
    if not thread_id:
        raise HTTPException(status_code=400, detail="Invalid thread id")

    try:
        with SessionLocal() as session:
            stmt = (
                select(EmailMessage)
                .where(
                    EmailMessage.user_id == current_user.id,
                    EmailMessage.gmail_thread_id == thread_id,
                )
                .order_by(EmailMessage.received_at.asc(), EmailMessage.id.asc())
            )
            messages = session.execute(stmt).scalars().all()

            if not messages:
                raise HTTPException(status_code=404, detail="Thread not found")

            categories: set[str] = set()
            has_important = False
            response_messages: list[ThreadMessage] = []

            for message in messages:
                if message.ai_category:
                    categories.add(message.ai_category)
                if message.is_important:
                    has_important = True

                response_messages.append(
                    ThreadMessage(
                        id=message.id,
                        subject=message.subject,
                        snippet=message.snippet,
                        body_text=message.get_body_text(),
                        body_html=message.get_body_html(),
                        ai_category=message.ai_category,
                        is_important=message.is_important,
                        received_at=message.received_at,
                        from_address=message.from_address,
                        to_address=message.to_address,
                    )
                )

            return ThreadDetailResponse(
                thread_id=thread_id,
                messages=response_messages,
                categories=sorted(categories),
                has_important=has_important,
            )
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=500, detail="Database unavailable") from exc
