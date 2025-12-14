from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Body
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user
from app.db.session import SessionLocal
from app.core.constants import EMAIL_CATEGORIES, IMPORTANT_EMAIL_CATEGORIES
from app.models.email_draft import EmailDraft
from app.models.email_message import EmailMessage
from app.models.user import User
from app.services.ai_service import ALLOWED_TONES
from app.services.draft_service import DraftService
from app.services.gmail_service import GmailAPIError, GmailNotLinkedError, GmailService
from app.services.audit_service import AuditAction, log_action
from app.core.metrics import record_reply_sent

router = APIRouter(prefix="", tags=["emails"])

CATEGORY_KEYS = [category.lower() for category in EMAIL_CATEGORIES]


class EmailStatsResponse(BaseModel):
    invoice: int
    customer_support: int
    lead: int
    admin: int
    personal: int
    important: int
    total: int


class EmailListItem(BaseModel):
    id: int
    subject: str
    snippet: str
    ai_category: Optional[str]
    received_at: datetime

    class Config:
        from_attributes = True


class EmailDetail(BaseModel):
    id: int
    subject: str
    snippet: str
    body_text: str
    body_html: Optional[str]
    labels: Optional[list | dict]
    ai_category: Optional[str]
    received_at: datetime
    gmail_thread_id: Optional[str]

    class Config:
        from_attributes = True


class DraftResponse(BaseModel):
    id: int
    email_message_id: int
    draft_text: str
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class GenerateDraftRequest(BaseModel):
    tone: Optional[str] = None


class UpdateDraftRequest(BaseModel):
    draft_text: str


@router.get("/stats", response_model=EmailStatsResponse)
def get_email_stats() -> EmailStatsResponse:
    """Aggregate counts of email messages by AI category.

    Any message whose ``ai_category`` is NULL (or an unexpected value) is treated as ``"triage"``.
    This keeps uncategorised messages visible for manual attention while maintaining consistent
    response keys for the dashboard.
    """
    counts = defaultdict(int)
    for category in CATEGORY_KEYS:
        counts[category] = 0

    try:
        with SessionLocal() as session:
            stmt = select(EmailMessage.ai_category, func.count()).group_by(EmailMessage.ai_category)
            for ai_category, count in session.execute(stmt):
                if ai_category and ai_category.upper() in EMAIL_CATEGORIES:
                    counts[ai_category.lower()] += count
                else:
                    counts["admin"] += count

            important_count = session.scalar(
                select(func.count()).where(
                    EmailMessage.is_important.is_(True)
                )
            ) or 0
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=500, detail="Database unavailable") from exc

    total = sum(counts[category] for category in CATEGORY_KEYS)

    return EmailStatsResponse(
        invoice=counts["invoice"],
        customer_support=counts["customer_support"],
        lead=counts["lead"],
        admin=counts["admin"],
        personal=counts["personal"],
        important=important_count,
        total=total,
    )


@router.get("", response_model=list[EmailListItem])
def list_emails(
    category: Optional[str] = None,
    limit: int = 20,
    offset: int = 0,
    current_user: User = Depends(get_current_user),
) -> list[EmailListItem]:
    """List emails for the authenticated user, optionally filtered by ai_category.

    Args:
        category: Optional ai_category filter (e.g., "invoice").
        limit: Number of results to return (default 20).
        offset: Number of results to skip (default 0).
    """
    if limit < 1 or limit > 100:
        raise HTTPException(status_code=400, detail="limit must be between 1 and 100")
    if offset < 0:
        raise HTTPException(status_code=400, detail="offset must be non-negative")

    try:
        with SessionLocal() as session:
            stmt = select(EmailMessage).where(EmailMessage.user_id == current_user.id)

            if category:
                normalized_category = category.upper()
                if normalized_category not in EMAIL_CATEGORIES:
                    raise HTTPException(status_code=400, detail="Unknown category")
                stmt = stmt.where(EmailMessage.ai_category == normalized_category)

            stmt = stmt.order_by(EmailMessage.received_at.desc()).limit(limit).offset(offset)
            messages = session.execute(stmt).scalars().all()

            return [EmailListItem.model_validate(msg) for msg in messages]
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=500, detail="Database unavailable") from exc


@router.get("/{email_id}", response_model=EmailDetail)
def get_email_detail(
    email_id: int,
    current_user: User = Depends(get_current_user),
) -> EmailDetail:
    """Fetch full details of a single email by ID.

    Only the authenticated user can access their own emails.
    """
    try:
        with SessionLocal() as session:
            stmt = select(EmailMessage).where(
                EmailMessage.id == email_id,
                EmailMessage.user_id == current_user.id,
            )
            message = session.execute(stmt).scalars().first()

            if not message:
                raise HTTPException(status_code=404, detail="Email not found")

            return EmailDetail.model_validate(message)
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=500, detail="Database unavailable") from exc


@router.post("/{email_id}/drafts/generate", response_model=DraftResponse)
def generate_draft(
    email_id: int,
    payload: GenerateDraftRequest | None = Body(default=None),
    current_user: User = Depends(get_current_user),
) -> DraftResponse:
    """Generate an AI-written reply draft for the given email.

    Creates or updates a draft for the email. Only the authenticated user can generate drafts for their emails.
    """
    try:
        with SessionLocal() as session:
            # Fetch the email
            stmt = select(EmailMessage).where(
                EmailMessage.id == email_id,
                EmailMessage.user_id == current_user.id,
            )
            message = session.execute(stmt).scalars().first()

            if not message:
                raise HTTPException(status_code=404, detail="Email not found")

            tone = (payload.tone if payload else None) or "professional"
            if tone.lower() not in ALLOWED_TONES:
                tone = "professional"

            # Generate draft using LLM
            draft_service = DraftService(session)
            draft_text = draft_service.generate_draft(message, tone)

            if not draft_text:
                raise HTTPException(
                    status_code=500,
                    detail="Failed to generate draft. LLM may not be configured.",
                )

            # Check if draft already exists
            existing_stmt = select(EmailDraft).where(
                EmailDraft.email_message_id == email_id,
                EmailDraft.user_id == current_user.id,
            )
            existing_draft = session.execute(existing_stmt).scalars().first()

            if existing_draft:
                existing_draft.draft_text = draft_text
                session.add(existing_draft)
                draft_obj = existing_draft
            else:
                new_draft = EmailDraft(
                    user_id=current_user.id,
                    email_message_id=email_id,
                    draft_text=draft_text,
                )
                session.add(new_draft)
                draft_obj = new_draft

            session.flush()
            log_action(
                session,
                user_id=current_user.id,
                action=AuditAction.DRAFT_GENERATED,
                metadata={"email_id": email_id, "draft_id": draft_obj.id, "tone": tone},
            )

            session.commit()
            session.refresh(draft_obj)

            return DraftResponse.model_validate(draft_obj)
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=500, detail="Database unavailable") from exc


@router.get("/drafts/{draft_id}", response_model=DraftResponse)
def get_draft(
    draft_id: int,
    current_user: User = Depends(get_current_user),
) -> DraftResponse:
    """Fetch a draft by ID.

    Only the authenticated user can access their own drafts.
    """
    try:
        with SessionLocal() as session:
            stmt = select(EmailDraft).where(
                EmailDraft.id == draft_id,
                EmailDraft.user_id == current_user.id,
            )
            draft = session.execute(stmt).scalars().first()

            if not draft:
                raise HTTPException(status_code=404, detail="Draft not found")

            return DraftResponse.model_validate(draft)
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=500, detail="Database unavailable") from exc


@router.put("/drafts/{draft_id}", response_model=DraftResponse)
def update_draft(
    draft_id: int,
    request: UpdateDraftRequest,
    current_user: User = Depends(get_current_user),
) -> DraftResponse:
    """Update draft text.

    Only the authenticated user can update their own drafts.
    """
    try:
        with SessionLocal() as session:
            stmt = select(EmailDraft).where(
                EmailDraft.id == draft_id,
                EmailDraft.user_id == current_user.id,
            )
            draft = session.execute(stmt).scalars().first()

            if not draft:
                raise HTTPException(status_code=404, detail="Draft not found")

            draft.draft_text = request.draft_text
            session.add(draft)
            session.commit()
            session.refresh(draft)

            return DraftResponse.model_validate(draft)
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=500, detail="Database unavailable") from exc


@router.post("/drafts/{draft_id}/send")
def send_draft(
    draft_id: int,
    current_user: User = Depends(get_current_user),
) -> dict[str, str]:
    """Send a draft as a reply.

    Placeholder endpoint. TODO: Implement actual email sending via Gmail API.
    """
    try:
        with SessionLocal() as session:
            stmt = (
                select(EmailDraft)
                .where(
                    EmailDraft.id == draft_id,
                    EmailDraft.user_id == current_user.id,
                )
                .options(selectinload(EmailDraft.email_message))
            )
            draft = session.execute(stmt).scalars().first()

            if not draft:
                raise HTTPException(status_code=404, detail="Draft not found")

            email = draft.email_message
            if not email or email.user_id != current_user.id:
                raise HTTPException(status_code=404, detail="Email not found for draft")

            gmail_service = GmailService()

            to_address = email.from_address or email.to_address
            if not to_address:
                raise HTTPException(
                    status_code=400,
                    detail="Original email is missing recipient information",
                )

            subject = email.subject or "(no subject)"
            if not subject.lower().startswith("re:"):
                subject = f"Re: {subject}"

            headers: dict[str, str] = {}
            if email.message_id:
                headers["In-Reply-To"] = email.message_id
            if email.references_header and email.message_id:
                headers["References"] = f"{email.references_header} {email.message_id}".strip()
            elif email.references_header:
                headers["References"] = email.references_header
            elif email.message_id:
                headers["References"] = email.message_id

            try:
                gmail_service.send_message(
                    current_user,
                    to=to_address,
                    subject=subject,
                    body_text=draft.draft_text,
                    thread_id=email.gmail_thread_id,
                    headers=headers,
                )
            except GmailNotLinkedError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            except GmailAPIError as exc:
                raise HTTPException(status_code=502, detail=str(exc)) from exc

            record_reply_sent()

            log_action(
                session,
                user_id=current_user.id,
                action=AuditAction.DRAFT_SENT,
                metadata={
                    "draft_id": draft.id,
                    "email_id": email.id,
                    "thread_id": email.gmail_thread_id,
                },
                correlation_id=current_request_id(),
            )

            session.commit()

            return {
                "status": "sent",
                "message": "Draft sent via Gmail",
            }
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=500, detail="Database unavailable") from exc
