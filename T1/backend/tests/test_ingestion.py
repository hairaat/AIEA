from datetime import datetime, timezone

from sqlalchemy import select

from app.models.email_message import EmailMessage
from app.models.user import User
from app.services.ingestion_service import EmailIngestionService


class StubGmailService:
    def __init__(self, payloads):
        self._payloads = {payload["gmail_message_id"]: payload for payload in payloads}

    def get_access_token_for_user(self, user):  # pragma: no cover - simple stub
        return "token"

    def list_recent_message_ids(self, user):
        return list(self._payloads.keys())

    def fetch_message(self, user, message_id):
        return self._payloads[message_id]


class StubAIService:
    def classify_email(self, subject, body_text):  # pragma: no cover - simple stub
        return "action_required" if "Action" in subject else "triage"


def test_ingestion_encrypts_bodies_and_sets_categories(db_session):
    user = User(email="ingest@example.com", hashed_password="not-used")
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    payloads = [
        {
            "gmail_message_id": "gmail-1",
            "subject": "Action Needed",
            "snippet": "Snippet 1",
            "body_text": "First body",
            "body_html": "<p>First body</p>",
            "labels": ["INBOX"],
            "received_at": datetime(2025, 2, 1, tzinfo=timezone.utc),
            "thread_id": "thread-1",
            "from_address": "sender@example.com",
            "to_address": "ingest@example.com",
            "message_id": "message-1",
            "references": None,
        },
        {
            "gmail_message_id": "gmail-2",
            "subject": "FYI",
            "snippet": "Snippet 2",
            "body_text": "Second body",
            "body_html": None,
            "labels": ["INBOX"],
            "received_at": datetime(2025, 2, 2, tzinfo=timezone.utc),
            "thread_id": "thread-2",
            "from_address": "sender@example.com",
            "to_address": "ingest@example.com",
            "message_id": "message-2",
            "references": None,
        },
    ]

    gmail_service = StubGmailService(payloads)
    ai_service = StubAIService()
    ingestion = EmailIngestionService(db_session, gmail_service=gmail_service, ai_service=ai_service)

    ingested, classified = ingestion.sync_user_mailbox(user)

    assert ingested == 2
    assert classified == 1  # only the first subject triggers action_required

    messages = db_session.execute(select(EmailMessage).where(EmailMessage.user_id == user.id)).scalars().all()
    assert len(messages) == 2

    for payload in payloads:
        stored = next(msg for msg in messages if msg.gmail_message_id == payload["gmail_message_id"])
        assert stored.encrypted_body_text is not None
        if payload["body_text"]:
            assert stored.encrypted_body_text != payload["body_text"]
            assert stored.get_body_text() == payload["body_text"]
        if payload["body_html"]:
            assert stored.encrypted_body_html != payload["body_html"]
            assert stored.get_body_html() == payload["body_html"]
        else:
            assert stored.encrypted_body_html is None
        expected_category = "action_required" if "Action" in payload["subject"] else "triage"
        assert stored.ai_category == expected_category
