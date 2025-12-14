from datetime import datetime, timezone

from app.models.email_message import EmailMessage
from app.models.user import User


def test_email_body_encryption_round_trip(db_session):
    user = User(email="enc@example.com", hashed_password="not-used")
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    message = EmailMessage(
        user_id=user.id,
        gmail_message_id="enc-msg-1",
        subject="Encrypted Message",
        snippet="Encrypted snippet",
        labels=["INBOX"],
        ai_category="triage",
        received_at=datetime(2025, 1, 1, tzinfo=timezone.utc),
    )
    message.set_body_text("Plaintext body")
    message.set_body_html("<p>Plaintext body</p>")

    db_session.add(message)
    db_session.commit()
    db_session.refresh(message)

    assert message.encrypted_body_text is not None
    assert message.encrypted_body_html is not None
    assert message.encrypted_body_text != "Plaintext body"
    assert message.encrypted_body_html != "<p>Plaintext body</p>"
    assert message.get_body_text() == "Plaintext body"
    assert message.get_body_html() == "<p>Plaintext body</p>"


def test_multiple_messages_store_unique_ciphertexts(db_session):
    user = User(email="enc-multi@example.com", hashed_password="not-used")
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    message1 = EmailMessage(
        user_id=user.id,
        gmail_message_id="enc-msg-2",
        subject="Encrypted Message 2",
        snippet="Encrypted snippet",
        labels=["INBOX"],
        ai_category="triage",
        received_at=datetime(2025, 1, 2, tzinfo=timezone.utc),
    )
    message1.set_body_text("Shared plaintext")

    message2 = EmailMessage(
        user_id=user.id,
        gmail_message_id="enc-msg-3",
        subject="Encrypted Message 3",
        snippet="Encrypted snippet",
        labels=["INBOX"],
        ai_category="triage",
        received_at=datetime(2025, 1, 3, tzinfo=timezone.utc),
    )
    message2.set_body_text("Shared plaintext")

    db_session.add_all([message1, message2])
    db_session.commit()

    assert message1.encrypted_body_text != message2.encrypted_body_text
    assert message1.get_body_text() == "Shared plaintext"
    assert message2.get_body_text() == "Shared plaintext"
