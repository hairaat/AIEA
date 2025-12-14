from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.api.deps import get_current_user
from app.db.session import SessionLocal
from app.models.email_draft import EmailDraft
from app.models.email_message import EmailMessage
from app.models.ingestion_run import IngestionRun
from app.models.user import User
from app.services.audit_service import AuditAction, log_action

router = APIRouter(prefix="/me", tags=["account"])


@router.post("/export")
def export_my_data(current_user: User = Depends(get_current_user)) -> Dict[str, Any]:
    """Return a JSON snapshot of the authenticated user's data.

    TODO: require recent re-authentication (password check or MFA challenge).
    """

    try:
        with SessionLocal() as session:
            user = session.get(User, current_user.id)
            if not user:
                raise HTTPException(status_code=404, detail="User not found")

            messages = (
                session.execute(
                    select(EmailMessage).where(EmailMessage.user_id == current_user.id).order_by(EmailMessage.id)
                )
                .scalars()
                .all()
            )
            drafts = (
                session.execute(
                    select(EmailDraft).where(EmailDraft.user_id == current_user.id).order_by(EmailDraft.id)
                )
                .scalars()
                .all()
            )
            runs = (
                session.execute(
                    select(IngestionRun).where(IngestionRun.user_id == current_user.id).order_by(IngestionRun.started_at)
                )
                .scalars()
                .all()
            )

            payload: Dict[str, Any] = {
                "profile": {
                    "id": user.id,
                    "email": user.email,
                    "gmail_email": user.gmail_email,
                    "created_at": user.created_at.isoformat() if user.created_at else None,
                },
                "emails": [
                    {
                        "id": message.id,
                        "subject": message.subject,
                        "snippet": message.snippet,
                        "body_text": message.get_body_text(),
                        "body_html": message.get_body_html(),
                        "labels": message.labels,
                        "ai_category": message.ai_category,
                        "is_important": message.is_important,
                        "received_at": message.received_at.isoformat() if message.received_at else None,
                        "gmail_thread_id": message.gmail_thread_id,
                        "from_address": message.from_address,
                        "to_address": message.to_address,
                        "message_id": message.message_id,
                        "references_header": message.references_header,
                    }
                    for message in messages
                ],
                "drafts": [
                    {
                        "id": draft.id,
                        "email_message_id": draft.email_message_id,
                        "draft_text": draft.draft_text,
                        "created_at": draft.created_at.isoformat() if draft.created_at else None,
                        "updated_at": draft.updated_at.isoformat() if draft.updated_at else None,
                    }
                    for draft in drafts
                ],
                "ingestion_runs": [
                    {
                        "id": run.id,
                        "started_at": run.started_at.isoformat() if run.started_at else None,
                        "finished_at": run.finished_at.isoformat() if run.finished_at else None,
                        "status": run.status,
                        "ingested_count": run.ingested_count,
                        "important_count": run.important_count,
                        "draft_count_created": run.draft_count_created,
                        "error_message": run.error_message,
                        "correlation_id": run.correlation_id,
                        "run_source": run.run_source,
                        "schedule_id": run.schedule_id,
                        "duration_ms": run.duration_ms,
                    }
                    for run in runs
                ],
            }

            log_action(
                session,
                user_id=current_user.id,
                action=AuditAction.DATA_EXPORT,
                metadata={"items": {"emails": len(payload["emails"]), "drafts": len(payload["drafts"]), "runs": len(payload["ingestion_runs"])}, "note": "MVP inline export"},
            )
            session.commit()

            return payload
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=500, detail="Database unavailable") from exc


@router.delete("/delete")
def delete_my_account(current_user: User = Depends(get_current_user)) -> Dict[str, str]:
    """Irreversibly delete the authenticated user's data.

    TODO: require recent re-authentication (password check or MFA challenge).
    """

    try:
        with SessionLocal() as session:
            user = session.get(User, current_user.id)
            if not user:
                raise HTTPException(status_code=404, detail="User not found")

            metadata = {"email": user.email, "gmail_email": user.gmail_email}

            # Remove Gmail linkage explicitly before deletion for clarity.
            user.gmail_refresh_token = None
            user.gmail_email = None

            log_action(
                session,
                user_id=current_user.id,
                action=AuditAction.DATA_DELETE,
                metadata=metadata,
            )

            session.delete(user)
            session.commit()

            return {"status": "deleted"}
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=500, detail="Database unavailable") from exc
