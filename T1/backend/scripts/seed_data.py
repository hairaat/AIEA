from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.models.email_message import EmailMessage
from app.models.user import User

AI_CATEGORIES = ["INVOICE", "CUSTOMER_SUPPORT", "LEAD", "ADMIN", "PERSONAL", None]


def seed_example_data() -> None:
    """Populate the database with a sample user and email messages for local testing."""
    with SessionLocal() as session:
        user = session.query(User).filter_by(email="operator@example.com").first()
        if not user:
            user = User(email="operator@example.com", hashed_password="not-used")
            session.add(user)
            session.flush()

        if session.query(EmailMessage).filter_by(user_id=user.id).count() > 0:
            return

        now = datetime.utcnow()
        messages = []
        for idx, category in enumerate(AI_CATEGORIES, start=1):
            message = EmailMessage(
                user_id=user.id,
                gmail_message_id=f"demo-msg-{idx}",
                subject=f"Demo message {idx}",
                snippet="This is a seeded message snippet.",
                labels=["INBOX", "UNREAD"],
                ai_category=category,
                received_at=now - timedelta(minutes=idx * 5),
            )
            message.set_body_text("Hello from the seed script!")
            message.set_body_html("<p>Hello from the seed script!</p>")
            messages.append(message)

        session.add_all(messages)
        session.commit()


if __name__ == "__main__":
    seed_example_data()
