from __future__ import annotations

import logging
from typing import Iterable, Optional

from sqlalchemy import asc, select
from sqlalchemy.orm import Session

from app.models.email_message import EmailMessage
from app.core.metrics import record_draft_generated
from app.services.ai_service import AIService, ALLOWED_TONES

logger = logging.getLogger(__name__)


class DraftService:
    """Service orchestrating AI-powered draft replies."""

    def __init__(self, db: Session) -> None:
        self._db = db
        self._ai_service = AIService()

    def generate_draft(
        self,
        message: EmailMessage,
        tone: str,
        operator_instructions: str | None = None,
    ) -> Optional[str]:
        if not message:
            return None

        tone_key = (tone or "professional").lower()
        if tone_key not in ALLOWED_TONES:
            tone_key = "professional"

        latest_body = self._extract_body_text(message)
        if not latest_body:
            logger.warning("Latest email message missing body; falling back to snippet")
            latest_body = message.snippet or "(no content)"

        thread_messages = self._load_thread_messages(message)
        summary = self._summarise_thread(thread_messages)

        category = message.ai_category or "ADMIN"

        draft = self._ai_service.generate_reply(
            subject=message.subject,
            category=category,
            latest_message=latest_body,
            thread_summary=summary or "",
            tone=tone_key,
            operator_instructions=operator_instructions,
        )

        if not draft:
            logger.warning(
                "Draft generation failed", extra={"email_id": message.id, "tone": tone_key}
            )
            return None

        record_draft_generated()
        return draft

    def _load_thread_messages(self, message: EmailMessage) -> Iterable[EmailMessage]:
        if message.gmail_thread_id:
            stmt = (
                select(EmailMessage)
                .where(
                    EmailMessage.user_id == message.user_id,
                    EmailMessage.gmail_thread_id == message.gmail_thread_id,
                )
                .order_by(asc(EmailMessage.received_at), asc(EmailMessage.id))
            )
            return self._db.execute(stmt).scalars().all()

        return [message]

    def _summarise_thread(self, messages: Iterable[EmailMessage]) -> Optional[str]:
        formatted: list[str] = []
        for index, msg in enumerate(messages, start=1):
            body = self._extract_body_text(msg) or msg.snippet or "(no content)"
            meta = f"Message {index} from {msg.from_address or 'Unknown sender'} to {msg.to_address or 'Unknown recipient'} on {msg.received_at.isoformat() if msg.received_at else 'unknown time'}"
            formatted.append(f"{meta}\n{body.strip()[:2000]}")

        summary = self._ai_service.summarise_thread(formatted)
        if summary:
            return summary

        # Fallback: join the last two snippets for minimal context
        fallback = "\n\n".join(item.split("\n", 1)[-1] for item in formatted[-2:])
        return fallback.strip()

    @staticmethod
    def _extract_body_text(message: EmailMessage) -> Optional[str]:
        try:
            body_text = message.get_body_text()
        except Exception:  # pragma: no cover - encryption failures already logged elsewhere
            logger.warning("Failed to decrypt body for message %s", message.id)
            return None

        return (body_text or "").strip() or None
