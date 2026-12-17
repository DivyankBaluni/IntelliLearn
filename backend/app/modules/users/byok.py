"""Per-user BYOK LLM key management and centralized provider resolution."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import httpx
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.llm.base import LLMNotConfigured, LLMProvider
from app.ai.llm.factory import get_llm_provider
from app.ai.llm.providers.groq import GroqProvider
from app.core.config import Settings
from app.core.crypto import (
    CryptoConfigError,
    SecretDecryptionError,
    decrypt_secret,
    encrypt_secret,
    mask_api_key,
)
from app.core.errors import ServiceUnavailableError, ValidationFailedError
from app.core.logging import get_logger
from app.modules.users.models import User, UserLLMKey
from app.modules.users.schemas import UserLLMKeyStatusOut, UserLLMKeyTestOut

logger = get_logger(__name__)

_SUPPORTED_PROVIDER = "groq"


def _validate_raw_api_key(raw_api_key: str) -> str:
    cleaned = raw_api_key.strip()
    if len(cleaned) < 16 or len(cleaned) > 512:
        raise ValidationFailedError(
            "Groq API key length is invalid.",
            code="invalid_api_key",
        )
    if any(ch.isspace() or ord(ch) < 32 for ch in cleaned):
        raise ValidationFailedError(
            "Groq API key must not contain whitespace or control characters.",
            code="invalid_api_key",
        )
    return cleaned


def get_user_llm_key_status(
    db: Session,
    user: User,
    *,
    provider: str = _SUPPORTED_PROVIDER,
) -> UserLLMKeyStatusOut:
    """Return safe configuration metadata for the authenticated user's Groq key."""
    row = db.execute(
        select(UserLLMKey).where(
            UserLLMKey.user_id == user.id,
            UserLLMKey.provider == provider,
        )
    ).scalar_one_or_none()
    if row is None:
        return UserLLMKeyStatusOut(configured=False, provider="groq")
    return UserLLMKeyStatusOut(
        configured=True,
        provider="groq",
        key_hint=row.key_hint,
        updated_at=row.updated_at,
    )


def save_user_llm_key(
    db: Session,
    user: User,
    *,
    raw_api_key: str,
    settings: Settings,
    provider: str = _SUPPORTED_PROVIDER,
) -> UserLLMKeyStatusOut:
    """Encrypt and store (or replace) the authenticated user's Groq API key."""
    cleaned = _validate_raw_api_key(raw_api_key)
    try:
        ciphertext = encrypt_secret(cleaned, settings)
    except CryptoConfigError as exc:
        raise ServiceUnavailableError(
            "Server key encryption is not configured.",
            code="encryption_not_configured",
        ) from exc

    hint = mask_api_key(cleaned)
    now = datetime.now(UTC)
    row = db.execute(
        select(UserLLMKey).where(
            UserLLMKey.user_id == user.id,
            UserLLMKey.provider == provider,
        )
    ).scalar_one_or_none()

    if row is None:
        row = UserLLMKey(
            user_id=user.id,
            provider=provider,
            encrypted_api_key=ciphertext,
            key_hint=hint,
            created_at=now,
            updated_at=now,
        )
        db.add(row)
    else:
        row.encrypted_api_key = ciphertext
        row.key_hint = hint
        row.updated_at = now

    db.commit()
    db.refresh(row)
    logger.info("user_llm_key_saved", user_id=str(user.id), provider=provider)
    return UserLLMKeyStatusOut(
        configured=True,
        provider="groq",
        key_hint=row.key_hint,
        updated_at=row.updated_at,
    )


def delete_user_llm_key(
    db: Session,
    user: User,
    *,
    provider: str = _SUPPORTED_PROVIDER,
) -> None:
    """Delete the authenticated user's stored Groq API key if present."""
    row = db.execute(
        select(UserLLMKey).where(
            UserLLMKey.user_id == user.id,
            UserLLMKey.provider == provider,
        )
    ).scalar_one_or_none()
    if row is not None:
        db.delete(row)
        db.commit()
        logger.info("user_llm_key_deleted", user_id=str(user.id), provider=provider)


def _load_decrypted_user_key(
    db: Session,
    user_id: uuid.UUID,
    settings: Settings,
    *,
    provider: str = _SUPPORTED_PROVIDER,
) -> str | None:
    row = db.execute(
        select(UserLLMKey).where(
            UserLLMKey.user_id == user_id,
            UserLLMKey.provider == provider,
        )
    ).scalar_one_or_none()
    if row is None:
        return None
    try:
        return decrypt_secret(row.encrypted_api_key, settings)
    except (CryptoConfigError, SecretDecryptionError) as exc:
        logger.warning("user_llm_key_decrypt_failed", user_id=str(user_id), provider=provider)
        raise LLMNotConfigured(
            "Your stored Groq API key could not be decrypted. Please re-enter it in Setup."
        ) from exc


def verify_user_llm_key(
    db: Session,
    user: User,
    *,
    settings: Settings,
    raw_api_key: str | None = None,
    provider: str = _SUPPORTED_PROVIDER,
    transport: httpx.BaseTransport | None = None,
) -> UserLLMKeyTestOut:
    """Test either a supplied candidate key or the user's saved encrypted key against Groq."""
    if raw_api_key is not None and raw_api_key.strip():
        candidate = _validate_raw_api_key(raw_api_key)
    else:
        try:
            saved = _load_decrypted_user_key(db, user.id, settings, provider=provider)
        except LLMNotConfigured as exc:
            return UserLLMKeyTestOut(valid=False, provider="groq", message=str(exc))
        if not saved:
            return UserLLMKeyTestOut(
                valid=False,
                provider="groq",
                message="No Groq API key is saved yet. Enter a key and click Test connection.",
            )
        candidate = saved

    model = settings.llm_model.strip()
    if not model or model == "CHANGE_ME":
        model = "openai/gpt-oss-120b"

    groq = GroqProvider(
        api_key=SecretStr(candidate),
        model=model,
        max_retries=0,
        transport=transport,
    )
    valid, message = groq.test_connection(timeout_s=min(15.0, float(settings.llm_timeout_seconds)))
    return UserLLMKeyTestOut(valid=valid, provider="groq", message=message)


def resolve_user_llm_provider(
    db: Session,
    user_id: uuid.UUID,
    settings: Settings,
    *,
    transport: httpx.BaseTransport | None = None,
) -> LLMProvider:
    """Centralized BYOK provider resolver. Never falls back to the developer's global key."""
    if settings.llm_provider == "fake":
        return get_llm_provider(settings)

    if settings.llm_provider != _SUPPORTED_PROVIDER:
        raise LLMNotConfigured(f"LLM provider '{settings.llm_provider}' is not supported for BYOK.")

    decrypted = _load_decrypted_user_key(db, user_id, settings, provider=_SUPPORTED_PROVIDER)
    if not decrypted:
        raise LLMNotConfigured(
            "Groq API key is not configured for your account. "
            "Open your profile menu and click Setup to add your Groq API key."
        )

    return get_llm_provider(
        settings,
        api_key_override=SecretStr(decrypted),
        transport=transport,
    )
