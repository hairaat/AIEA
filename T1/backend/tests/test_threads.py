from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

from app.api.v1 import routes_threads
from app.models.email_message import EmailMessage
from app.models.user import User


def _create_user(db_session, email: str) -> User:
    user = User(email=email, hashed_password="hashed-password")
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@contextmanager
def _session_override(session):
    try:
        yield session
    finally:
        pass


def _create_message(
    db_session,
    *,
    user_id: int,
    gmail_message_id: str,
    thread_id: str,
    subject: str,
    snippet: str,
    body: str,
    ai_category: str,
    received_at: datetime,
) -> EmailMessage:
    message = EmailMessage(
        user_id=user_id,
        gmail_message_id=gmail_message_id,
        subject=subject,
        snippet=snippet,
        labels=["INBOX"],
        gmail_thread_id=thread_id,
        received_at=received_at,
    )
    message.set_body_text(body)
    message.set_body_html(f"<p>{body}</p>")
    message.update_ai_category(ai_category)

    db_session.add(message)
    db_session.commit()
    db_session.refresh(message)
    return message


def test_list_threads_summarises_latest_message(monkeypatch, db_session):
    email = "threads@example.com"
    user = _create_user(db_session, email)

    now = datetime.now(timezone.utc)

    # Create two threads with different category mixes and timestamps
    message_a1 = _create_message(
        db_session,
        user_id=user.id,
        gmail_message_id="gmail-msg-1",
        thread_id="thread-1",
        subject="Invoice reminder",
        snippet="Please review the invoice",
        body="Invoice body",
        ai_category="INVOICE",
        received_at=now - timedelta(minutes=10),
    )
    message_a2 = _create_message(
        db_session,
        user_id=user.id,
        gmail_message_id="gmail-msg-2",
        thread_id="thread-1",
        subject="Follow up",
        snippet="Just checking in",
        body="Follow up body",
        ai_category="ADMIN",
        received_at=now - timedelta(minutes=5),
    )
    message_b1 = _create_message(
        db_session,
        user_id=user.id,
        gmail_message_id="gmail-msg-3",
        thread_id="thread-2",
        subject="Weekend plans",
        snippet="Let's catch up",
        body="Personal body",
        ai_category="PERSONAL",
        received_at=now - timedelta(minutes=2),
    )

    with monkeypatch.context() as m:
        m.setattr(routes_threads, "SessionLocal", lambda: _session_override(db_session))
        data = routes_threads.list_threads(category=None, limit=20, offset=0, current_user=user)
    assert {item.thread_id for item in data} == {"thread-1", "thread-2"}

    thread_map = {item.thread_id: item for item in data}

    thread1 = thread_map["thread-1"]
    assert thread1.message_count == 2
    assert thread1.categories == ["ADMIN", "INVOICE"]
    assert thread1.has_important is True
    assert thread1.latest_message.id == message_a2.id
    assert thread1.latest_message.subject == message_a2.subject

    thread2 = thread_map["thread-2"]
    assert thread2.message_count == 1
    assert thread2.categories == ["PERSONAL"]
    assert thread2.has_important is False
    assert thread2.latest_message.id == message_b1.id


def test_list_threads_supports_category_filter(monkeypatch, db_session):
    email = "threads-filter@example.com"
    user = _create_user(db_session, email)

    now = datetime.now(timezone.utc)

    _create_message(
        db_session,
        user_id=user.id,
        gmail_message_id="gmail-msg-10",
        thread_id="thread-important",
        subject="Invoice",
        snippet="Invoice snippet",
        body="Invoice body",
        ai_category="INVOICE",
        received_at=now,
    )
    _create_message(
        db_session,
        user_id=user.id,
        gmail_message_id="gmail-msg-11",
        thread_id="thread-personal",
        subject="Friends",
        snippet="Friends snippet",
        body="Friends body",
        ai_category="PERSONAL",
        received_at=now - timedelta(minutes=1),
    )

    with monkeypatch.context() as m:
        m.setattr(routes_threads, "SessionLocal", lambda: _session_override(db_session))
        data = routes_threads.list_threads(category="personal", limit=20, offset=0, current_user=user)
    assert len(data) == 1
    assert data[0].thread_id == "thread-personal"


def test_thread_detail_returns_ordered_messages_with_bodies(monkeypatch, db_session):
    email = "threads-detail@example.com"
    user = _create_user(db_session, email)

    now = datetime.now(timezone.utc)

    older = _create_message(
        db_session,
        user_id=user.id,
        gmail_message_id="gmail-msg-20",
        thread_id="thread-detail",
        subject="Initial",
        snippet="Initial snippet",
        body="Initial body",
        ai_category="ADMIN",
        received_at=now - timedelta(hours=1),
    )
    newer = _create_message(
        db_session,
        user_id=user.id,
        gmail_message_id="gmail-msg-21",
        thread_id="thread-detail",
        subject="Reply",
        snippet="Reply snippet",
        body="Reply body",
        ai_category="INVOICE",
        received_at=now,
    )

    with monkeypatch.context() as m:
        m.setattr(routes_threads, "SessionLocal", lambda: _session_override(db_session))
        data = routes_threads.get_thread_detail(thread_id="thread-detail", current_user=user)

    assert data.thread_id == "thread-detail"
    assert data.categories == ["ADMIN", "INVOICE"]
    assert data.has_important is True
    assert [message.id for message in data.messages] == [older.id, newer.id]
    assert data.messages[0].body_text == "Initial body"
    assert data.messages[1].body_html == "<p>Reply body</p>"
