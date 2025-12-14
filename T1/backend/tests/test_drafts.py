from datetime import datetime, timezone

from sqlalchemy import select

from app.models.email_draft import EmailDraft
from app.models.email_message import EmailMessage
from app.models.user import User


def test_generate_draft_creates_record(monkeypatch, client, db_session):
    email = "drafts-user@example.com"
    password = "strong-password"

    register_response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password},
    )
    assert register_response.status_code == 201

    login_response = client.post(
        "/api/v1/auth/login",
        data={"username": email, "password": password},
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    assert login_response.status_code == 200

    user = db_session.execute(select(User).where(User.email == email)).scalars().first()
    assert user is not None

    message = EmailMessage(
        user_id=user.id,
        gmail_message_id="draft-msg-1",
        subject="Need help",
        snippet="Snippet",
        labels=["INBOX"],
        ai_category="triage",
        received_at=datetime(2025, 3, 1, tzinfo=timezone.utc),
    )
    message.set_body_text("Original email body")
    message.set_body_html("<p>Original email body</p>")

    db_session.add(message)
    db_session.commit()
    db_session.refresh(message)

    def mock_generate_draft(self, subject, body_text):  # pragma: no cover - deterministic stub
        return "Draft response"

    monkeypatch.setattr("app.api.v1.routes_emails.DraftService.generate_draft", mock_generate_draft)

    response = client.post(f"/api/v1/emails/{message.id}/drafts/generate")
    assert response.status_code == 200
    data = response.json()
    assert data["draft_text"] == "Draft response"
    assert data["email_message_id"] == message.id

    stored_draft = db_session.execute(select(EmailDraft).where(EmailDraft.email_message_id == message.id)).scalars().first()
    assert stored_draft is not None
    assert stored_draft.draft_text == "Draft response"
    assert stored_draft.user_id == user.id
