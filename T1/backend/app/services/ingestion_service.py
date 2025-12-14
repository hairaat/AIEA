from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.logging_config import current_request_id
from app.core.metrics import record_ingestion_run
from app.models.email_message import EmailMessage
from app.models.ingestion_run import IngestionRun
from app.models.sync_schedule import SyncSchedule
from app.models.user import User
from app.services.ai_service import AIService
from app.services.gmail_service import GmailAPIError, GmailService, GmailNotLinkedError
from app.services.audit_service import AuditAction, log_action


class EmailIngestionService:
    """Synchronise Gmail messages into the local database.

    This service currently operates on stubbed Gmail data via :class:`GmailService` but
    follows the same control flow required for production integration.
    """

    def __init__(
        self,
        db: Session,
        gmail_service: GmailService | None = None,
        ai_service: AIService | None = None,
    ) -> None:
        self._db = db
        self._gmail_service = gmail_service or GmailService()
        self._ai_service = ai_service or AIService()

    def sync_user_mailbox(
        self,
        user: User,
        *,
        correlation_id: Optional[str] = None,
        run_source: str = "manual",
        schedule: Optional[SyncSchedule] = None,
    ) -> tuple[int, int, IngestionRun]:
        """Sync the user's mailbox into the database.

        Returns a tuple of (ingested_count, classified_count).
        """
        logger = logging.getLogger(__name__)

        correlation_id = correlation_id or current_request_id() or str(uuid.uuid4())
        started_at = datetime.now(timezone.utc)

        run = IngestionRun(
            user_id=user.id,
            started_at=started_at,
            status="success",
            correlation_id=correlation_id,
            run_source=run_source,
            schedule_id=schedule.id if schedule else None,
        )
        self._db.add(run)
        self._db.commit()
        self._db.refresh(run)

        logger.info(
            "Starting Gmail ingestion",
            extra={
                "user_id": user.id,
                "run_id": run.id,
                "correlation_id": correlation_id,
                "run_source": run_source,
                "schedule_id": schedule.id if schedule else None,
            },
        )

        ingested = 0
        classified = 0
        important = 0

        try:
            # Raise early if Gmail is not linked (the GmailService surfaces a descriptive error).
            self._gmail_service.get_access_token_for_user(user)

            message_ids = self._gmail_service.list_recent_message_ids(user)
            for message_id in message_ids:
                try:
                    payload = self._gmail_service.fetch_message(user, message_id)
                except GmailAPIError as fetch_err:
                    logger.warning(
                        "Failed to fetch Gmail message",
                        extra={
                            "user_id": user.id,
                            "run_id": run.id,
                            "message_id": message_id,
                            "correlation_id": correlation_id,
                            "run_source": run_source,
                            "schedule_id": schedule.id if schedule else None,
                            "error": str(fetch_err),
                        },
                    )
                    run.status = "partial"
                    if not run.error_message:
                        run.error_message = str(fetch_err)
                    continue

                ingested_delta, classification_applied, is_important = self._upsert_email_message(
                    user, payload
                )
                ingested += ingested_delta
                if classification_applied:
                    classified += 1
                if is_important:
                    important += 1

            run.ingested_count = ingested
            run.important_count = important
            run.draft_count_created = 0

            if run.status != "partial":
                run.status = "success"

            audit_action: AuditAction | None
            if run_source == "manual":
                audit_action = AuditAction.SYNC_MANUAL
            elif run_source == "autosync":
                audit_action = AuditAction.SYNC_AUTOSYNC
            else:
                audit_action = None

            if audit_action:
                log_action(
                    self._db,
                    user_id=user.id,
                    action=audit_action,
                    metadata={
                        "run_id": run.id,
                        "ingested": ingested,
                        "classified": classified,
                        "important": important,
                        "run_source": run_source,
                        "schedule_id": schedule.id if schedule else None,
                    },
                    correlation_id=correlation_id,
                )

            self._db.commit()

            logger.info(
                "Completed Gmail ingestion",
                extra={
                    "user_id": user.id,
                    "run_id": run.id,
                    "ingested": ingested,
                    "classified": classified,
                    "important": important,
                    "correlation_id": correlation_id,
                    "status": run.status,
                    "run_source": run_source,
                    "schedule_id": schedule.id if schedule else None,
                },
            )

            return ingested, classified, run
        except GmailNotLinkedError as exc:
            self._db.rollback()
            run.status = "error"
            run.error_message = str(exc)
            raise
        except Exception as exc:  # pragma: no cover - defensive logging
            self._db.rollback()
            run.status = "partial" if ingested > 0 else "error"
            run.error_message = str(exc)
            logger.exception(
                "Gmail ingestion failed",
                extra={
                    "user_id": user.id,
                    "run_id": run.id,
                    "correlation_id": correlation_id,
                    "run_source": run_source,
                    "schedule_id": schedule.id if schedule else None,
                },
            )
            raise
        finally:
            finished_at = datetime.now(timezone.utc)
            run.finished_at = finished_at
            run.duration_ms = int((finished_at - started_at).total_seconds() * 1000)
            self._db.add(run)
            self._db.commit()
            record_ingestion_run(run.run_source, run.status, run.duration_ms)

    def _upsert_email_message(self, user: User, payload: dict) -> tuple[int, bool, bool]:
        stmt = select(EmailMessage).where(
            EmailMessage.user_id == user.id,
            EmailMessage.gmail_message_id == payload["gmail_message_id"],
        )
        existing = self._db.execute(stmt).scalars().first()

        classification = self._ai_service.classify_email(
            payload.get("subject", ""), payload.get("body_text", "")
        )

        if existing:
            # For now the stub data is static, but update fields to mirror real behaviour.
            existing.subject = payload["subject"]
            existing.snippet = payload["snippet"]
            existing.set_body_text(payload.get("body_text"))
            existing.set_body_html(payload.get("body_html"))
            existing.labels = payload["labels"]
            existing.gmail_thread_id = payload.get("thread_id")
            existing.from_address = payload.get("from_address")
            existing.to_address = payload.get("to_address")
            existing.message_id = payload.get("message_id")
            existing.references_header = payload.get("references")
            existing.received_at = payload["received_at"]
            # Reclassify each sync to keep stats aligned with the latest heuristics.
            existing.update_ai_category(classification)
            return 1, True, existing.is_important

        email_message = EmailMessage(
            user_id=user.id,
            gmail_message_id=payload["gmail_message_id"],
            subject=payload["subject"],
            snippet=payload["snippet"],
            labels=payload["labels"],
            gmail_thread_id=payload.get("thread_id"),
            from_address=payload.get("from_address"),
            to_address=payload.get("to_address"),
            message_id=payload.get("message_id"),
            references_header=payload.get("references"),
            received_at=payload["received_at"],
        )

        email_message.set_body_text(payload.get("body_text"))
        email_message.set_body_html(payload.get("body_html"))
        email_message.update_ai_category(classification)

        self._db.add(email_message)
        return 1, True, email_message.is_important
