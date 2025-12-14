from __future__ import annotations

import logging
from typing import Optional
from urllib.parse import urlencode

import httpx
from pydantic import BaseModel

from app.core.config import settings


logger = logging.getLogger(__name__)


class GoogleOAuthError(RuntimeError):
    """Raised when Google OAuth interactions fail."""


class TokenData(BaseModel):
    access_token: str
    refresh_token: Optional[str]
    token_type: str
    expires_in: int
    id_token: Optional[str] = None


class GoogleOAuthService:
    AUTH_BASE_URL = "https://accounts.google.com/o/oauth2/v2/auth"
    TOKEN_URL = "https://oauth2.googleapis.com/token"
    USER_INFO_URL = "https://www.googleapis.com/oauth2/v2/userinfo"
    SCOPES = (
        "https://www.googleapis.com/auth/gmail.modify",
        "https://www.googleapis.com/auth/userinfo.email",
    )

    def __init__(self) -> None:
        self._client_id = settings.GOOGLE_CLIENT_ID
        self._client_secret = settings.GOOGLE_CLIENT_SECRET
        self._redirect_uri = settings.GOOGLE_OAUTH_REDIRECT_URI

        if not self._client_id or not self._client_secret:
            logger.warning("Google OAuth client credentials are not configured.")

    def get_authorization_url(self, state: str | None = None) -> str:
        """Return a Google OAuth authorization URL for initiating the consent flow."""

        params = {
            "client_id": self._client_id,
            "redirect_uri": self._redirect_uri,
            "response_type": "code",
            "scope": " ".join(self.SCOPES),
            "access_type": "offline",
            "include_granted_scopes": "true",
            "prompt": "consent",
        }

        if state:
            params["state"] = state

        return f"{self.AUTH_BASE_URL}?{urlencode(params)}"

    def exchange_code_for_tokens(self, code: str) -> TokenData:
        """Exchange an authorization code for Google OAuth tokens."""

        payload = {
            "code": code,
            "client_id": self._client_id,
            "client_secret": self._client_secret,
            "redirect_uri": self._redirect_uri,
            "grant_type": "authorization_code",
        }

        response_data = self._post_token_request(payload)

        try:
            return TokenData(
                access_token=response_data["access_token"],
                refresh_token=response_data.get("refresh_token"),
                token_type=response_data["token_type"],
                expires_in=int(response_data.get("expires_in", 0)),
                id_token=response_data.get("id_token"),
            )
        except KeyError as exc:
            raise GoogleOAuthError("Google token response missing expected fields") from exc

    def refresh_access_token(self, refresh_token: str) -> str:
        """Refresh an access token using a Google OAuth refresh token."""

        payload = {
            "refresh_token": refresh_token,
            "client_id": self._client_id,
            "client_secret": self._client_secret,
            "grant_type": "refresh_token",
        }

        response_data = self._post_token_request(payload)

        if "access_token" not in response_data:
            raise GoogleOAuthError("Google refresh response missing access_token")

        return str(response_data["access_token"])

    def fetch_user_email(self, access_token: str) -> str:
        """Fetch the Gmail address associated with the provided access token."""

        headers = {"Authorization": f"Bearer {access_token}"}

        try:
            with httpx.Client(timeout=10.0) as client:
                response = client.get(self.USER_INFO_URL, headers=headers)
        except httpx.HTTPError as exc:
            raise GoogleOAuthError("Failed to reach Google userinfo endpoint") from exc

        data = self._parse_response(response, "userinfo")

        email = data.get("email")
        if not email:
            raise GoogleOAuthError("Email not present in Google userinfo response")

        return str(email)

    def _post_token_request(self, payload: dict[str, str]) -> dict[str, object]:
        try:
            with httpx.Client(timeout=10.0) as client:
                response = client.post(self.TOKEN_URL, data=payload)
        except httpx.HTTPError as exc:
            raise GoogleOAuthError("Failed to reach Google token endpoint") from exc

        return self._parse_response(response, "token")

    def _parse_response(self, response: httpx.Response, name: str) -> dict[str, object]:
        try:
            data = response.json()
        except ValueError as exc:
            raise GoogleOAuthError(f"Google {name} response was not valid JSON") from exc

        if response.status_code >= 400:
            error_description = data.get("error_description") or data.get("error")
            raise GoogleOAuthError(
                f"Google {name} request failed ({response.status_code}): {error_description}"
            )

        if isinstance(data, dict) and data.get("error"):
            raise GoogleOAuthError(f"Google {name} returned error: {data['error']}")

        return data


def get_google_oauth_service() -> GoogleOAuthService:
    return GoogleOAuthService()
