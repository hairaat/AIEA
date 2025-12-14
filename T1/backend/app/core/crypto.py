from __future__ import annotations

import base64
import logging
from typing import Optional

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import settings


logger = logging.getLogger(__name__)


class EncryptionError(RuntimeError):
    """Raised when encryption or decryption fails."""


def encrypt_value(plaintext: str) -> str:
    """Encrypt a plaintext string using Fernet symmetric encryption.

    Raises:
        EncryptionError: if encryption key is not configured or encryption fails.
    """
    if not settings.ENCRYPTION_KEY:
        raise EncryptionError(
            "ENCRYPTION_KEY not configured. Generate one via: "
            "python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'"
        )

    try:
        cipher = Fernet(settings.ENCRYPTION_KEY.encode())
        encrypted = cipher.encrypt(plaintext.encode())
        return encrypted.decode()
    except (ValueError, TypeError) as exc:
        raise EncryptionError(f"Encryption key is invalid: {exc}") from exc
    except Exception as exc:
        raise EncryptionError(f"Encryption failed: {exc}") from exc


def decrypt_value(ciphertext: str) -> str:
    """Decrypt a Fernet-encrypted string.

    Raises:
        EncryptionError: if decryption key is not configured or decryption fails.
    """
    if not settings.ENCRYPTION_KEY:
        raise EncryptionError(
            "ENCRYPTION_KEY not configured. Generate one via: "
            "python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'"
        )

    try:
        cipher = Fernet(settings.ENCRYPTION_KEY.encode())
        decrypted = cipher.decrypt(ciphertext.encode())
        return decrypted.decode()
    except InvalidToken as exc:
        raise EncryptionError("Decryption failed: invalid token or corrupted data") from exc
    except (ValueError, TypeError) as exc:
        raise EncryptionError(f"Encryption key is invalid: {exc}") from exc
    except Exception as exc:
        raise EncryptionError(f"Decryption failed: {exc}") from exc


def encrypt_large_text(plaintext: Optional[str]) -> Optional[str]:
    """Encrypt arbitrarily large text blobs, returning None for empty input."""

    if plaintext is None:
        return None

    return encrypt_value(plaintext)


def decrypt_large_text(ciphertext: Optional[str]) -> Optional[str]:
    """Decrypt large text blobs, returning None when ciphertext is missing."""

    if ciphertext is None:
        return None

    return decrypt_value(ciphertext)
