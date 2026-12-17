"""Authenticated symmetric encryption (Fernet) for per-user API keys."""

from __future__ import annotations

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import _LLM_ENC_PLACEHOLDER, Settings

_DEV_FALLBACK_SEED = b"intellilearn-dev-only-byok-fernet-key-do-not-use-in-prod"


class CryptoConfigError(ValueError):
    """Raised when the master encryption key is missing or invalid."""


class SecretDecryptionError(ValueError):
    """Raised when stored ciphertext cannot be decrypted or authenticated."""


def _dev_fallback_fernet_key() -> bytes:
    """Deterministic dev/test-only Fernet key (never derived from JWT_SECRET_KEY)."""
    digest = hashlib.sha256(_DEV_FALLBACK_SEED).digest()
    return base64.urlsafe_b64encode(digest)


def _get_fernet(settings: Settings) -> Fernet:
    raw = settings.llm_key_encryption_secret.get_secret_value().strip()
    jwt_val = settings.jwt_secret_key.get_secret_value().strip()
    if raw and raw == jwt_val:
        raise CryptoConfigError("LLM_KEY_ENCRYPTION_SECRET must never reuse JWT_SECRET_KEY.")

    if not raw or raw == _LLM_ENC_PLACEHOLDER:
        if settings.environment == "production":
            raise CryptoConfigError(
                "LLM_KEY_ENCRYPTION_SECRET must be a valid Fernet key in production."
            )
        return Fernet(_dev_fallback_fernet_key())

    try:
        return Fernet(raw.encode("utf-8"))
    except (ValueError, TypeError) as exc:
        raise CryptoConfigError("LLM_KEY_ENCRYPTION_SECRET is not a valid Fernet key.") from exc


def encrypt_secret(plaintext: str, settings: Settings) -> str:
    """Encrypt a plaintext API key using authenticated Fernet encryption."""
    cleaned = plaintext.strip()
    if not cleaned:
        raise ValueError("Secret to encrypt must not be empty.")
    fernet = _get_fernet(settings)
    return fernet.encrypt(cleaned.encode("utf-8")).decode("utf-8")


def decrypt_secret(ciphertext: str, settings: Settings) -> str:
    """Decrypt and authenticate a Fernet-encrypted API key."""
    fernet = _get_fernet(settings)
    try:
        return fernet.decrypt(ciphertext.encode("utf-8")).decode("utf-8")
    except (InvalidToken, ValueError, TypeError) as exc:
        raise SecretDecryptionError(
            "Stored API key could not be decrypted or failed authentication."
        ) from exc


def mask_api_key(plaintext: str) -> str:
    """Return a non-sensitive masked display hint for an API key (never the full key)."""
    cleaned = plaintext.strip()
    if len(cleaned) < 8:
        return "••••"
    prefix = cleaned[:4] if cleaned.startswith("gsk_") else ""
    suffix = cleaned[-4:]
    return f"{prefix}••••{suffix}"
