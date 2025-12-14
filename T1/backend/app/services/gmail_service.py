from __future__ import annotations

import base64
import logging
import re
import time
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import formatdate
from enum import Enum
from html import unescape
from typing import Dict, List, Optional, Tuple

import httpx

from app.core.crypto import EncryptionError, decrypt_value
from app.core.logging_config import current_request_id
from app.core.metrics import record_gmail_error
from app.models.user import User
from app.services.google_oauth import GoogleOAuthError, GoogleOAuthService


logger = logging.getLogger(__name__)


class GmailNotLinkedError(RuntimeError):
    """Raised when attempting Gmail operations for a user without a refresh token."""


class GmailError(Enum):
    INVALID_GRANT = "invalid_grant"
    RATE_LIMIT = "rate_limit"
    QUOTA_EXCEEDED = "quota_exceeded"
    NETWORK_ERROR = "network_error"
    TRANSIENT_ERROR = "transient_error"
    PERMANENT_ERROR = "permanent_error"


RETRYABLE_ERRORS = {GmailError.NETWORK_ERROR, GmailError.TRANSIENT_ERROR}


class GmailAPIError(RuntimeError):
    """Raised when Gmail API interactions fail."""

    def __init__(
        self,
        message: str,
        *,
        error_type: GmailError = GmailError.PERMANENT_ERROR,
        status_code: Optional[int] = None,
        payload: Optional[Dict[str, object]] = None,
    ) -> None:
        super().__init__(message)
        self.error_type = error_type
        self.status_code = status_code
        self.payload = payload


class GmailService:
    """Facade around Gmail API operations backed by `httpx`."""

    LIST_MESSAGES_URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages"
    MESSAGE_URL_TEMPLATE = "https://gmail.googleapis.com/gmail/v1/users/me/messages/{message_id}"
    SEND_MESSAGE_URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"
    MAX_RESULTS = 20
    _RETRY_BACKOFFS = (0.5, 1.0, 2.0)

    _HTML_TAG_RE = re.compile(r"<[^>]+>")

    def __init__(self, oauth_service: Optional[GoogleOAuthService] = None) -> None:
        self._oauth_service = oauth_service or GoogleOAuthService()
        self._access_token_cache: Dict[int, str] = {}

    def get_access_token_for_user(self, user: User) -> str:
        """Return a Gmail access token for the user, refreshing when necessary."""

        if not user.gmail_refresh_token:
            raise GmailNotLinkedError(
                "User has not linked Gmail. Call /api/v1/gmail/oauth/login first."
            )

        cached = self._access_token_cache.get(user.id)
        if cached:
            return cached

        # Decrypt the stored refresh token
        try:
            decrypted_token = decrypt_value(user.gmail_refresh_token)
        except EncryptionError as exc:
            error_type = GmailError.PERMANENT_ERROR
            record_gmail_error(error_type.value)
            raise GmailAPIError(
                f"Failed to decrypt refresh token: {exc}",
                error_type=error_type,
            ) from exc

        try:
            access_token = self._oauth_service.refresh_access_token(decrypted_token)
        except GoogleOAuthError as exc:
            message = str(exc)
            error_type = (
                GmailError.INVALID_GRANT if "invalid_grant" in message.lower() else GmailError.PERMANENT_ERROR
            )
            record_gmail_error(error_type.value)
            raise GmailAPIError(
                f"Failed to refresh Gmail access token: {message}",
                error_type=error_type,
            ) from exc

        self._access_token_cache[user.id] = access_token
        return access_token

    def list_recent_message_ids(
        self, user: User, *, access_token: Optional[str] = None
    ) -> List[str]:
        """Return a list of recent Gmail message IDs for the given user."""

        data, token = self._request_json(
            user,
            "GET",
            self.LIST_MESSAGES_URL,
            access_token=access_token,
            params={"maxResults": self.MAX_RESULTS, "labelIds": "INBOX"},
        )

        messages = data.get("messages", [])
        ids = [message["id"] for message in messages if "id" in message]
        logger.debug("Fetched %s Gmail message IDs for user %s", len(ids), user.id)
        return ids

    def fetch_message(
        self, user: User, gmail_message_id: str, *, access_token: Optional[str] = None
    ) -> dict:
        """Return a full Gmail message payload mapped to the local schema."""

        message_url = self.MESSAGE_URL_TEMPLATE.format(message_id=gmail_message_id)
        data, _ = self._request_json(
            user,
            "GET",
            message_url,
            access_token=access_token,
            params={"format": "full"},
        )

        payload = data.get("payload", {})
        subject = self._extract_header(payload, "subject") or "(no subject)"
        snippet = unescape(data.get("snippet", ""))
        labels = list(data.get("labelIds", []))

        body_text, body_html = self._extract_bodies(payload)
        if not body_text and body_html:
            body_text = self._strip_html(body_html)
        body_text = body_text or snippet

        internal_date = data.get("internalDate")
        try:
            received_at = datetime.fromtimestamp(int(internal_date) / 1000, tz=timezone.utc)
        except (TypeError, ValueError):
            logger.warning(
                "Gmail message %s missing valid internalDate; defaulting to current time",
                gmail_message_id,
            )
            received_at = datetime.now(tz=timezone.utc)

        thread_id = data.get("threadId")
        from_address = self._extract_header(payload, "from")
        to_address = self._extract_header(payload, "to")
        message_id = self._extract_header(payload, "message-id")
        references = self._extract_header(payload, "references")

        return {
            "gmail_message_id": gmail_message_id,
            "subject": subject,
            "snippet": snippet,
            "body_text": body_text,
            "body_html": body_html,
            "labels": labels,
            "received_at": received_at,
            "thread_id": thread_id,
            "from_address": from_address,
            "to_address": to_address,
            "message_id": message_id,
            "references": references,
        }

    def send_message(
        self,
        user: User,
        *,
        to: str,
        subject: str,
        body_text: str,
        thread_id: Optional[str] = None,
        headers: Optional[Dict[str, str]] = None,
    ) -> dict:
        """Send an email via the Gmail API on behalf of the authenticated user."""

        if not to:
            raise GmailAPIError("Recipient address is required to send a message")

        message = EmailMessage()
        message["To"] = to
        message["Subject"] = subject
        message["Date"] = formatdate(localtime=True)

        for key, value in (headers or {}).items():
            if not value:
                continue
            # Avoid overwriting core headers already set above.
            if key.lower() in {"to", "subject"}:
                continue
            message[key] = value

        message.set_content(body_text, subtype="plain", charset="utf-8")

        encoded_message = base64.urlsafe_b64encode(message.as_bytes()).decode("utf-8").rstrip("=")

        payload: Dict[str, object] = {"raw": encoded_message}
        if thread_id:
            payload["threadId"] = thread_id

        data, _ = self._request_json(
            user,
            "POST",
            self.SEND_MESSAGE_URL,
            json=payload,
        )

        logger.info("Sent Gmail message for user %s to %s", user.id, to)
        return data

    # Internal helpers -----------------------------------------------------------------

    def _request_json(
        self,
        user: User,
        method: str,
        url: str,
        *,
        access_token: Optional[str] = None,
        params: Optional[Dict[str, object]] = None,
        json: Optional[Dict[str, object]] = None,
    ) -> Tuple[Dict[str, object], str]:
        token = access_token or self.get_access_token_for_user(user)
        response = self._send_request_with_retry(
            method,
            url,
            token,
            params=params,
            json=json,
            allowed_statuses={401},
            user_id=user.id,
        )

        if response.status_code == 401:
            # Access token may have expired; refresh and retry once.
            self._access_token_cache.pop(user.id, None)
            token = self.get_access_token_for_user(user)
            response = self._send_request_with_retry(
                method,
                url,
                token,
                params=params,
                json=json,
                allowed_statuses=None,
                user_id=user.id,
            )

        data = self._parse_json_response(response)

        self._access_token_cache[user.id] = token
        return data, token

    def _send_request_with_retry(
        self,
        method: str,
        url: str,
        access_token: str,
        *,
        params: Optional[Dict[str, object]] = None,
        json: Optional[Dict[str, object]] = None,
        allowed_statuses: Optional[set[int]] = None,
        user_id: Optional[int] = None,
    ) -> httpx.Response:
        allowed_statuses = allowed_statuses or set()
        max_attempts = len(self._RETRY_BACKOFFS) + 1
        correlation_id = current_request_id()

        for attempt in range(1, max_attempts + 1):
            try:
                response = self._send_request(
                    method,
                    url,
                    access_token,
                    params=params,
                    json=json,
                )
            except GmailAPIError as exc:
                record_gmail_error(exc.error_type.value)
                if exc.error_type in RETRYABLE_ERRORS and attempt < max_attempts:
                    sleep_duration = self._RETRY_BACKOFFS[attempt - 1]
                    logger.warning(
                        "Retrying Gmail request after network error",
                        extra={
                            "method": method,
                            "url": url,
                            "attempt": attempt,
                            "next_attempt": attempt + 1,
                            "backoff_seconds": sleep_duration,
                            "error_type": exc.error_type.value,
                            "user_id": user_id,
                            "correlation_id": correlation_id,
                        },
                    )
                    time.sleep(sleep_duration)
                    continue
                raise

            if response.status_code >= 400 and response.status_code not in allowed_statuses:
                payload = self._extract_error_payload(response)
                error_type = self._classify_gmail_error(payload, response.status_code)
                message = self._extract_error_message(payload) or response.text.strip()
                message = message or f"Gmail API request failed ({response.status_code})"
                exc = GmailAPIError(
                    message,
                    error_type=error_type,
                    status_code=response.status_code,
                    payload=payload,
                )
                record_gmail_error(exc.error_type.value)
                if error_type in RETRYABLE_ERRORS and attempt < max_attempts:
                    sleep_duration = self._RETRY_BACKOFFS[attempt - 1]
                    logger.warning(
                        "Retrying Gmail request after API error",
                        extra={
                            "method": method,
                            "url": url,
                            "attempt": attempt,
                            "next_attempt": attempt + 1,
                            "backoff_seconds": sleep_duration,
                            "error_type": exc.error_type.value,
                            "status_code": response.status_code,
                            "user_id": user_id,
                            "correlation_id": correlation_id,
                        },
                    )
                    time.sleep(sleep_duration)
                    continue
                raise exc

            return response

        error_type = GmailError.TRANSIENT_ERROR
        record_gmail_error(error_type.value)
        raise GmailAPIError(
            "Gmail API request exhausted retries",
            error_type=error_type,
        )

    def _send_request(
        self,
        method: str,
        url: str,
        access_token: str,
        *,
        params: Optional[Dict[str, object]] = None,
        json: Optional[Dict[str, object]] = None,
    ) -> httpx.Response:
        headers = {"Authorization": f"Bearer {access_token}"}
        if json is not None:
            headers["Content-Type"] = "application/json"

        try:
            with httpx.Client(timeout=10.0) as client:
                response = client.request(
                    method,
                    url,
                    params=params,
                    json=json,
                    headers=headers,
                )
        except httpx.TimeoutException as exc:
            error_type = GmailError.NETWORK_ERROR
            record_gmail_error(error_type.value)
            raise GmailAPIError(
                f"Gmail request timed out: {exc}",
                error_type=error_type,
            ) from exc
        except httpx.RequestError as exc:
            error_type = GmailError.NETWORK_ERROR
            record_gmail_error(error_type.value)
            raise GmailAPIError(
                f"Failed to communicate with Gmail API: {exc}",
                error_type=error_type,
            ) from exc

        return response

    def _parse_json_response(self, response: httpx.Response) -> Dict[str, object]:
        try:
            return response.json()
        except ValueError as exc:
            error_type = GmailError.TRANSIENT_ERROR
            record_gmail_error(error_type.value)
            raise GmailAPIError(
                "Gmail API response was not valid JSON",
                error_type=error_type,
                status_code=response.status_code,
            ) from exc

    def _extract_error_payload(self, response: httpx.Response) -> Optional[Dict[str, object]]:
        try:
            payload = response.json()
            if isinstance(payload, dict):
                return payload
        except ValueError:
            pass
        text = response.text.strip()
        if text:
            return {"raw": text[:500]}
        return None

    def _extract_error_message(self, payload: Optional[Dict[str, object]]) -> Optional[str]:
        if not isinstance(payload, dict):
            return None
        error = payload.get("error")
        if isinstance(error, dict):
            message = error.get("message")
            if isinstance(message, str):
                return message
        if isinstance(error, str):
            return error
        return None

    def _collect_error_strings(self, payload: Optional[Dict[str, object]]) -> List[str]:
        values: List[str] = []
        if not isinstance(payload, dict):
            return values

        error = payload.get("error")
        if isinstance(error, dict):
            for key in ("status", "message", "code"):
                value = error.get(key)
                if isinstance(value, str):
                    values.append(value.lower())
            errors = error.get("errors")
            if isinstance(errors, list):
                for item in errors:
                    if isinstance(item, dict):
                        reason = item.get("reason")
                        if isinstance(reason, str):
                            values.append(reason.lower())
                        message = item.get("message")
                        if isinstance(message, str):
                            values.append(message.lower())
        elif isinstance(error, str):
            values.append(error.lower())

        error_description = payload.get("error_description")
        if isinstance(error_description, str):
            values.append(error_description.lower())

        return values

    def _classify_gmail_error(
        self,
        payload: Optional[Dict[str, object]],
        status_code: Optional[int],
    ) -> GmailError:
        if status_code is None:
            return GmailError.NETWORK_ERROR

        if status_code == 401:
            strings = self._collect_error_strings(payload)
            if any("invalid_grant" in value for value in strings):
                return GmailError.INVALID_GRANT
            return GmailError.PERMANENT_ERROR

        if status_code == 429:
            return GmailError.RATE_LIMIT

        if status_code == 403:
            strings = self._collect_error_strings(payload)
            if any("ratelimit" in value for value in strings):
                return GmailError.RATE_LIMIT
            if any("quota" in value for value in strings):
                return GmailError.QUOTA_EXCEEDED

        if status_code in {500, 502, 503, 504}:
            return GmailError.TRANSIENT_ERROR

        if status_code in {408}:
            return GmailError.NETWORK_ERROR

        strings = self._collect_error_strings(payload)
        if any("ratelimit" in value for value in strings):
            return GmailError.RATE_LIMIT
        if any("quota" in value for value in strings):
            return GmailError.QUOTA_EXCEEDED
        if any(value in {"backenderror", "internalerror"} for value in strings):
            return GmailError.TRANSIENT_ERROR

        return GmailError.PERMANENT_ERROR

    def _extract_header(self, payload: Dict[str, object], name: str) -> Optional[str]:
        headers = payload.get("headers", [])
        for header in headers:
            if header.get("name", "").lower() == name.lower():
                return header.get("value")
        return None

    def _extract_bodies(self, payload: Dict[str, object]) -> Tuple[Optional[str], Optional[str]]:
        if not payload:
            return None, None

        text_body: Optional[str] = None
        html_body: Optional[str] = None
        stack: List[Dict[str, object]] = [payload]

        while stack:
            part = stack.pop()
            mime_type = part.get("mimeType", "")
            body = part.get("body", {}) or {}
            data = body.get("data")

            parts = part.get("parts")
            if parts:
                stack.extend(parts)

            if not data:
                continue

            decoded = self._decode_body(data)
            if mime_type == "text/plain" and not text_body:
                text_body = decoded
            elif mime_type == "text/html" and not html_body:
                html_body = decoded
            elif not mime_type and not text_body:
                # Some messages include body data on the root payload without mimeType.
                text_body = decoded

        return text_body, html_body

    def _decode_body(self, data: str) -> str:
        padding = '=' * (-len(data) % 4)
        try:
            decoded_bytes = base64.urlsafe_b64decode(data + padding)
        except (base64.binascii.Error, ValueError) as exc:
            logger.warning("Failed to decode Gmail message body: %s", exc)
            return ""
        return decoded_bytes.decode("utf-8", errors="replace")

    def _strip_html(self, html: str) -> str:
        return unescape(self._HTML_TAG_RE.sub("", html))
