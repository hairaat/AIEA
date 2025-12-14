from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy models."""

    pass


from .email_message import EmailMessage
from .ingestion_lock import IngestionLock
from .ingestion_run import IngestionRun
from .sync_schedule import SyncSchedule
from .user import User
from .audit_log import AuditLog

__all__ = [
    "Base",
    "User",
    "EmailMessage",
    "IngestionRun",
    "SyncSchedule",
    "IngestionLock",
    "AuditLog",
]
