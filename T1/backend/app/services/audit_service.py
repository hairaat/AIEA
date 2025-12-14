from __future__ import annotations

from enum import Enum
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.core.logging_config import current_request_id
from app.models.audit_log import AuditLog


class AuditAction(str, Enum):
    LOGIN = "login"
    LOGOUT = "logout"
    GMAIL_LINKED = "gmail_linked"
    SYNC_MANUAL = "sync_manual"
    SYNC_AUTOSYNC = "sync_autosync"
    DRAFT_GENERATED = "draft_generated"
    DRAFT_SENT = "draft_sent"
    DATA_EXPORT = "data_export"
    DATA_DELETE = "data_delete"


def log_action(
    session: Session,
    *,
    user_id: Optional[int],
    action: AuditAction | str,
    metadata: Optional[Dict[str, Any]] = None,
    correlation_id: Optional[str] = None,
) -> AuditLog:
    """Persist an audit log entry for the given user action."""

    resolved_correlation_id = correlation_id or current_request_id() or None
    entry = AuditLog(
        user_id=user_id,
        action=str(action),
        metadata=metadata or None,
        correlation_id=resolved_correlation_id,
    )
    session.add(entry)
    # Let caller decide when to commit to align with existing transaction usage.
    return entry
