from __future__ import annotations

import argparse
import logging
from typing import Optional

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import select

from app.core.config import settings
from app.db.session import SessionLocal
from app.models.email_message import EmailMessage
from app.models.user import User

logger = logging.getLogger("rotate_encryption_key")


class RotationError(RuntimeError):
    """Raised when encryption key rotation cannot complete."""


def _decrypt(decryptor: Fernet, value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    decrypted = decryptor.decrypt(value.encode())
    return decrypted.decode()


def _encrypt(encryptor: Fernet, value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    encrypted = encryptor.encrypt(value.encode())
    return encrypted.decode()


def rotate_user_tokens(session, decryptor: Fernet, encryptor: Fernet, *, dry_run: bool) -> int:
    """Re-encrypt Gmail refresh tokens for all users."""

    updated = 0
    result = session.execute(
        select(User).where(User.gmail_refresh_token.is_not(None))
    )

    for user in result.scalars().all():
        assert user.gmail_refresh_token is not None
        try:
            plaintext = _decrypt(decryptor, user.gmail_refresh_token)
        except InvalidToken as exc:
            raise RotationError(
                f"Failed to decrypt gmail_refresh_token for user {user.id}"
            ) from exc

        encrypted = _encrypt(encryptor, plaintext)
        if not dry_run:
            user.gmail_refresh_token = encrypted
        updated += 1

    return updated


def rotate_email_message_bodies(
    session,
    decryptor: Fernet,
    encryptor: Fernet,
    *,
    dry_run: bool,
) -> tuple[int, int]:
    """Re-encrypt email body text and HTML payloads."""

    text_updated = 0
    html_updated = 0

    result = session.execute(
        select(EmailMessage).where(
            EmailMessage.encrypted_body_text.is_not(None)
            | EmailMessage.encrypted_body_html.is_not(None)
        )
    )

    for message in result.scalars().all():
        if message.encrypted_body_text:
            try:
                plaintext_text = _decrypt(decryptor, message.encrypted_body_text)
            except InvalidToken as exc:
                raise RotationError(
                    f"Failed to decrypt body_text for email {message.id}"
                ) from exc

            encrypted_text = _encrypt(encryptor, plaintext_text)
            if not dry_run:
                message.encrypted_body_text = encrypted_text
            text_updated += 1

        if message.encrypted_body_html:
            try:
                plaintext_html = _decrypt(decryptor, message.encrypted_body_html)
            except InvalidToken as exc:
                raise RotationError(
                    f"Failed to decrypt body_html for email {message.id}"
                ) from exc

            encrypted_html = _encrypt(encryptor, plaintext_html)
            if not dry_run:
                message.encrypted_body_html = encrypted_html
            html_updated += 1

    return text_updated, html_updated


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Rotate encryption for Gmail refresh tokens and email message bodies.",
    )
    parser.add_argument(
        "--old-key",
        help="Base64 Fernet key currently used to encrypt existing data. Defaults to settings.ENCRYPTION_KEY.",
    )
    parser.add_argument(
        "--new-key",
        required=True,
        help="Base64 Fernet key that should replace the old key.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Run without persisting changes.",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        help="Python logging level (default: INFO).",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    logging.basicConfig(level=getattr(logging, args.log_level.upper(), logging.INFO))

    old_key = args.old_key or settings.ENCRYPTION_KEY
    if not old_key:
        raise RotationError("Old encryption key not provided and settings.ENCRYPTION_KEY is empty.")

    try:
        decryptor = Fernet(old_key.encode())
    except (ValueError, TypeError) as exc:
        raise RotationError("Old encryption key is invalid.") from exc

    try:
        encryptor = Fernet(args.new_key.encode())
    except (ValueError, TypeError) as exc:
        raise RotationError("New encryption key is invalid.") from exc

    logger.info("Starting encryption key rotation", extra={"dry_run": args.dry_run})

    with SessionLocal() as session:
        try:
            tokens_rotated = rotate_user_tokens(session, decryptor, encryptor, dry_run=args.dry_run)
            text_rotated, html_rotated = rotate_email_message_bodies(
                session, decryptor, encryptor, dry_run=args.dry_run
            )

            if args.dry_run:
                session.rollback()
            else:
                session.commit()
        except Exception:
            session.rollback()
            logger.exception("Rotation failed; rolled back changes")
            raise

    logger.info(
        "Completed rotation",
        extra={
            "tokens_rotated": tokens_rotated,
            "text_rotated": text_rotated,
            "html_rotated": html_rotated,
            "dry_run": args.dry_run,
        },
    )


if __name__ == "__main__":
    main()
