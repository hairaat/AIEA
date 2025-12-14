from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.crypto import EncryptionError, encrypt_value
from app.core.logging_config import current_request_id
from app.db.session import get_db
from app.models.user import User
from app.services.ai_service import AIService
from app.services.gmail_service import (
    GmailAPIError,
    GmailError,
    GmailNotLinkedError,
    GmailService,
)
from app.services.google_oauth import (
    GoogleOAuthError,
    GoogleOAuthService,
    get_google_oauth_service,
)
from app.services.ingestion_service import EmailIngestionService
from app.services.audit_service import AuditAction, log_action

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/gmail", tags=["gmail"])


@router.get("/oauth/login")
def google_login(
    state: Optional[str] = Query(default=None, description="Opaque state to round-trip"),
    service: GoogleOAuthService = Depends(get_google_oauth_service),
    current_user: User = Depends(get_current_user),
) -> dict[str, str]:
    """Return a Google OAuth authorization URL for user consent.

    Requires authentication so the frontend can tie the login flow to the active user.
    """

    authorization_url = service.get_authorization_url(state)
    return {"authorization_url": authorization_url}


@router.get("/oauth/callback")
def google_callback(
    code: Optional[str] = Query(default=None, description="Authorization code returned by Google"),
    state: Optional[str] = Query(default=None, description="Original state value"),
    service: GoogleOAuthService = Depends(get_google_oauth_service),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, object]:
    """Handle Google OAuth callback, exchange code for tokens, and persist to user."""

    if not code:
        raise HTTPException(status_code=400, detail="Missing 'code' query parameter")

    try:
        token_data = service.exchange_code_for_tokens(code)
    except GoogleOAuthError as exc:
        raise HTTPException(status_code=400, detail=f"Token exchange failed: {str(exc)}") from exc

    try:
        gmail_email = service.fetch_user_email(token_data.access_token)
    except GoogleOAuthError as exc:
        raise HTTPException(status_code=400, detail=f"Failed to fetch user email: {str(exc)}") from exc

    current_user.gmail_email = gmail_email

    # Encrypt the refresh token before storing
    if token_data.refresh_token:
        try:
            encrypted_token = encrypt_value(token_data.refresh_token)
            current_user.gmail_refresh_token = encrypted_token
        except EncryptionError as exc:
            raise HTTPException(
                status_code=500,
                detail=f"Failed to encrypt refresh token: {str(exc)}",
            ) from exc
    else:
        current_user.gmail_refresh_token = None

    log_action(
        db,
        user_id=current_user.id,
        action=AuditAction.GMAIL_LINKED,
        metadata={"gmail_email": gmail_email, "state": state},
    )

    db.add(current_user)
    db.commit()
    db.refresh(current_user)

    return {
        "status": "linked",
        "gmail_email": gmail_email,
        "state": state,
        "has_refresh_token": token_data.refresh_token is not None,
    }


@router.post("/sync")
def gmail_sync(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, object]:
    """Ingest recent Gmail messages for the authenticated user."""

    if not current_user.gmail_refresh_token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User has not linked Gmail yet.",
        )

    gmail_service = GmailService()
    ai_service = AIService()
    ingestion_service = EmailIngestionService(
        db=db, gmail_service=gmail_service, ai_service=ai_service
    )

    correlation_id = current_request_id() or None

    try:
        ingested, classified, run = ingestion_service.sync_user_mailbox(current_user)
    except GmailNotLinkedError:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={
                "detail": "Gmail is not linked. Please connect your Gmail account first.",
                "code": "gmail_not_linked",
                "correlation_id": correlation_id,
            },
        )
    except GmailAPIError as exc:
        logger.exception("Gmail sync failed for user %s", current_user.id)

        error_type = exc.error_type if isinstance(exc, GmailAPIError) else GmailError.PERMANENT_ERROR

        if error_type == GmailError.INVALID_GRANT:
            status_code = status.HTTP_401_UNAUTHORIZED
            code = "gmail_reauth_required"
            detail = "Your Gmail connection has expired or been revoked. Please reconnect Gmail."
        elif error_type in {GmailError.RATE_LIMIT, GmailError.QUOTA_EXCEEDED}:
            status_code = status.HTTP_429_TOO_MANY_REQUESTS
            code = "gmail_rate_limited"
            detail = "Gmail API quota reached. Please wait a bit before syncing again."
        elif error_type in {GmailError.TRANSIENT_ERROR, GmailError.NETWORK_ERROR}:
            status_code = status.HTTP_503_SERVICE_UNAVAILABLE
            code = "gmail_transient_error"
            detail = "Gmail is temporarily unavailable. Please try again shortly."
        else:
            status_code = status.HTTP_502_BAD_GATEWAY
            code = "gmail_unknown_error"
            detail = "Unexpected Gmail error. Please try again."

        return JSONResponse(
            status_code=status_code,
            content={
                "detail": detail,
                "code": code,
                "correlation_id": correlation_id,
            },
        )
    except Exception:
        logger.exception("Unexpected error during Gmail sync for user %s", current_user.id)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "detail": "Unexpected server error while syncing Gmail.",
                "code": "server_error",
                "correlation_id": correlation_id,
            },
        )

    logger.info(
        "Gmail sync complete",
        extra={
            "user_id": current_user.id,
            "ingested": ingested,
            "classified": classified,
            "correlation_id": correlation_id,
            "run_id": run.id,
        },
    )

    log_action(
        db,
        user_id=current_user.id,
        action=AuditAction.SYNC_MANUAL,
        metadata={
            "ingested": ingested,
            "classified": classified,
            "run_id": run.id,
        },
        correlation_id=correlation_id,
    )
    db.commit()

    return {
        "status": "ok",
        "ingested": ingested,
        "user_id": current_user.id,
        "classified": classified,
        "run_id": run.id,
        "correlation_id": correlation_id,
    }
