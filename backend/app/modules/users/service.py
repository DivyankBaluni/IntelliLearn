"""Users & authentication service: registration, email verification, JWT sessions, reset."""

from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.email import EmailMessage, is_local_outbox_active, send_email
from app.core.enums import AuthTokenPurpose, UserRole
from app.core.errors import (
    ConflictError,
    ForbiddenError,
    UnauthorizedError,
    ValidationFailedError,
)
from app.core.logging import get_logger
from app.core.security import (
    check_needs_rehash,
    create_access_token,
    generate_opaque_token,
    hash_password,
    hash_token,
    validate_password_strength,
    verify_password,
)
from app.modules.users.models import AuthToken, RefreshToken, User
from app.modules.users.schemas import AuthSessionOut, RegisterOut, UserOut

logger = get_logger(__name__)

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _normalize_email(email: str) -> str:
    cleaned = email.strip().lower()
    if not _EMAIL_RE.match(cleaned) or len(cleaned) > 254:
        raise ValidationFailedError("Enter a valid email address.", code="invalid_email")
    return cleaned


def ensure_single_user(db: Session, settings: Settings) -> User:
    """Return the configured single-user account, creating it if absent."""
    email = settings.single_user_email.strip()
    existing = db.execute(
        select(User).where(func.lower(User.email) == email.lower())
    ).scalar_one_or_none()
    if existing is not None:
        if not existing.email_verified:
            existing.email_verified = True
            existing.verified_at = datetime.now(UTC)
            db.commit()
            db.refresh(existing)
        return existing

    user = User(
        email=email,
        display_name=settings.single_user_name.strip()[:100] or "Student",
        password_hash=None,
        role=UserRole.STUDENT.value,
        is_active=True,
        email_verified=True,
        verified_at=datetime.now(UTC),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _issue_auth_token(
    db: Session,
    *,
    user_id: uuid.UUID,
    purpose: AuthTokenPurpose,
    ttl: timedelta,
) -> str:
    now = datetime.now(UTC)
    db.execute(
        update(AuthToken)
        .where(
            AuthToken.user_id == user_id,
            AuthToken.purpose == purpose.value,
            AuthToken.used_at.is_(None),
        )
        .values(used_at=now)
    )
    raw = generate_opaque_token(32)
    row = AuthToken(
        user_id=user_id,
        purpose=purpose.value,
        token_hash=hash_token(raw),
        expires_at=now + ttl,
    )
    db.add(row)
    return raw


def _send_verification_email(settings: Settings, email: str, raw_token: str) -> None:
    link = f"{settings.frontend_base_url.rstrip('/')}/#/verify-email?token={raw_token}"
    send_email(
        settings,
        EmailMessage(
            to_email=email,
            subject="Verify your IntelliLearn email",
            body_text=(
                "Welcome to IntelliLearn.\n\n"
                f"Verify your email by opening:\n{link}\n\n"
                f"Or enter this verification token:\n{raw_token}\n"
            ),
        ),
    )


def _send_password_reset_email(settings: Settings, email: str, raw_token: str) -> None:
    link = f"{settings.frontend_base_url.rstrip('/')}/#/reset-password?token={raw_token}"
    send_email(
        settings,
        EmailMessage(
            to_email=email,
            subject="Reset your IntelliLearn password",
            body_text=(
                "We received a request to reset your IntelliLearn password.\n\n"
                f"Reset your password by opening:\n{link}\n\n"
                f"Or enter this reset token:\n{raw_token}\n"
            ),
        ),
    )


def register_user(
    db: Session,
    settings: Settings,
    *,
    email: str,
    display_name: str,
    password: str,
) -> RegisterOut:
    """Register a new user account with argon2id password hashing."""
    if not settings.allow_registration:
        raise ForbiddenError("Registration is currently disabled.", code="registration_disabled")

    norm_email = _normalize_email(email)
    clean_name = display_name.strip()
    if not clean_name:
        raise ValidationFailedError("Display name is required.", code="invalid_display_name")
    validate_password_strength(password)

    existing = db.execute(
        select(User).where(func.lower(User.email) == norm_email)
    ).scalar_one_or_none()
    if existing is not None:
        raise ConflictError("An account with this email already exists.", code="email_exists")

    now = datetime.now(UTC)
    verified = not settings.email_verification_required
    user = User(
        email=norm_email,
        display_name=clean_name[:100],
        password_hash=hash_password(password),
        role=UserRole.STUDENT.value,
        is_active=True,
        email_verified=verified,
        verified_at=now if verified else None,
    )
    db.add(user)
    db.flush()

    local_outbox = is_local_outbox_active(settings)
    if not verified:
        raw_token = _issue_auth_token(
            db,
            user_id=user.id,
            purpose=AuthTokenPurpose.EMAIL_VERIFICATION,
            ttl=timedelta(hours=settings.email_verification_ttl_hours),
        )
        db.commit()
        db.refresh(user)
        _send_verification_email(settings, user.email, raw_token)
        if local_outbox:
            msg = (
                "Account created. Local development mail outbox is active (SMTP is not "
                "configured, so emails are not sent to Gmail). Open the Local Outbox below "
                "or check data/tmp/dev_outbox.txt to verify your account."
            )
        else:
            msg = "Account created. Please check your email inbox to verify your address."
    else:
        db.commit()
        db.refresh(user)
        msg = "Account created and ready to sign in."

    return RegisterOut(
        user=UserOut.model_validate(user),
        message=msg,
        verification_required=not verified,
        email_delivery_mode="local_outbox" if local_outbox else "smtp",
    )


def verify_email_token(db: Session, *, raw_token: str) -> None:
    """Validate an email verification token and activate verification status."""
    now = datetime.now(UTC)
    token_row = db.execute(
        select(AuthToken).where(
            AuthToken.token_hash == hash_token(raw_token.strip()),
            AuthToken.purpose == AuthTokenPurpose.EMAIL_VERIFICATION.value,
        )
    ).scalar_one_or_none()
    if token_row is None or token_row.used_at is not None or token_row.expires_at < now:
        raise ValidationFailedError(
            "Verification token is invalid or expired.",
            code="invalid_auth_token",
        )

    user = db.execute(select(User).where(User.id == token_row.user_id)).scalar_one_or_none()
    if user is None or not user.is_active:
        raise ValidationFailedError(
            "Verification token is invalid or expired.",
            code="invalid_auth_token",
        )

    token_row.used_at = now
    user.email_verified = True
    if user.verified_at is None:
        user.verified_at = now
    db.commit()


def resend_verification_email(db: Session, settings: Settings, *, email: str) -> None:
    """Re-issue an email verification token if the user exists and is unverified."""
    norm_email = _normalize_email(email)
    user = db.execute(select(User).where(func.lower(User.email) == norm_email)).scalar_one_or_none()
    if user is None or not user.is_active or user.email_verified:
        return
    raw_token = _issue_auth_token(
        db,
        user_id=user.id,
        purpose=AuthTokenPurpose.EMAIL_VERIFICATION,
        ttl=timedelta(hours=settings.email_verification_ttl_hours),
    )
    db.commit()
    _send_verification_email(settings, user.email, raw_token)


def authenticate_user(
    db: Session,
    settings: Settings,
    *,
    email: str,
    password: str,
) -> tuple[AuthSessionOut, str]:
    """Authenticate by email/password and return (AuthSessionOut, raw_refresh_token)."""
    norm_email = _normalize_email(email)
    user = db.execute(select(User).where(func.lower(User.email) == norm_email)).scalar_one_or_none()

    if user is None or not user.password_hash or not verify_password(password, user.password_hash):
        logger.warning("auth_login_failed", reason="invalid_credentials")
        raise UnauthorizedError("Invalid email or password.", code="invalid_credentials")

    if not user.is_active:
        logger.warning("auth_login_failed", reason="inactive_user", user_id=str(user.id))
        raise UnauthorizedError("Invalid email or password.", code="invalid_credentials")

    if settings.email_verification_required and not user.email_verified:
        raise ForbiddenError(
            "Please verify your email address before signing in.",
            code="email_not_verified",
        )

    if check_needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)

    return issue_session_tokens(db, settings, user=user)


def issue_session_tokens(
    db: Session,
    settings: Settings,
    *,
    user: User,
    family_id: uuid.UUID | None = None,
) -> tuple[AuthSessionOut, str]:
    """Create an access token and persisted refresh token."""
    now = datetime.now(UTC)
    fam = family_id or uuid.uuid4()
    raw_refresh = generate_opaque_token(32)
    refresh_row = RefreshToken(
        user_id=user.id,
        family_id=fam,
        token_hash=hash_token(raw_refresh),
        expires_at=now + timedelta(days=settings.jwt_refresh_ttl_days),
    )
    db.add(refresh_row)
    db.commit()
    db.refresh(user)

    access_token, expires_in = create_access_token(user, settings)
    return (
        AuthSessionOut(
            access_token=access_token,
            expires_in=expires_in,
            user=UserOut.model_validate(user),
        ),
        raw_refresh,
    )


def refresh_session_tokens(
    db: Session,
    settings: Settings,
    *,
    raw_refresh_token: str | None,
) -> tuple[AuthSessionOut, str]:
    """Rotate a refresh token; reuse of a revoked/rotated token revokes the entire family."""
    if not raw_refresh_token:
        raise UnauthorizedError("Refresh token is missing.", code="invalid_refresh_token")

    now = datetime.now(UTC)
    token_row = db.execute(
        select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw_refresh_token))
    ).scalar_one_or_none()
    if token_row is None:
        raise UnauthorizedError("Invalid refresh token.", code="invalid_refresh_token")

    # Theft detection: if a rotated/revoked token is presented again, revoke the whole family.
    if token_row.revoked_at is not None or token_row.replaced_by_id is not None:
        db.execute(
            update(RefreshToken)
            .where(RefreshToken.family_id == token_row.family_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        db.commit()
        logger.warning(
            "refresh_token_reuse_detected",
            user_id=str(token_row.user_id),
            family_id=str(token_row.family_id),
        )
        raise UnauthorizedError(
            "Session invalidated due to token reuse. Please sign in again.",
            code="invalid_refresh_token",
        )

    if token_row.expires_at < now:
        token_row.revoked_at = now
        db.commit()
        raise UnauthorizedError("Refresh token has expired.", code="invalid_refresh_token")

    user = db.execute(select(User).where(User.id == token_row.user_id)).scalar_one_or_none()
    if user is None or not user.is_active:
        raise UnauthorizedError("User account is inactive.", code="invalid_refresh_token")
    if settings.email_verification_required and not user.email_verified:
        raise UnauthorizedError("Email address is not verified.", code="email_not_verified")

    new_raw = generate_opaque_token(32)
    new_row = RefreshToken(
        user_id=user.id,
        family_id=token_row.family_id,
        token_hash=hash_token(new_raw),
        expires_at=now + timedelta(days=settings.jwt_refresh_ttl_days),
    )
    db.add(new_row)
    db.flush()
    token_row.revoked_at = now
    token_row.replaced_by_id = new_row.id
    db.commit()

    access_token, expires_in = create_access_token(user, settings)
    return (
        AuthSessionOut(
            access_token=access_token,
            expires_in=expires_in,
            user=UserOut.model_validate(user),
        ),
        new_raw,
    )


def logout_session(db: Session, *, raw_refresh_token: str | None) -> None:
    """Revoke the refresh token family for the current session."""
    if not raw_refresh_token:
        return
    now = datetime.now(UTC)
    token_row = db.execute(
        select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw_refresh_token))
    ).scalar_one_or_none()
    if token_row is None:
        return
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.family_id == token_row.family_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    db.commit()


def request_password_reset(db: Session, settings: Settings, *, email: str) -> None:
    """Issue a password reset token if the account exists and is active."""
    norm_email = _normalize_email(email)
    user = db.execute(select(User).where(func.lower(User.email) == norm_email)).scalar_one_or_none()
    if user is None or not user.is_active:
        return
    raw_token = _issue_auth_token(
        db,
        user_id=user.id,
        purpose=AuthTokenPurpose.PASSWORD_RESET,
        ttl=timedelta(minutes=settings.password_reset_ttl_minutes),
    )
    db.commit()
    _send_password_reset_email(settings, user.email, raw_token)


def reset_password(db: Session, *, raw_token: str, new_password: str) -> None:
    """Consume a password reset token, update password_hash, and revoke all sessions."""
    validate_password_strength(new_password)
    now = datetime.now(UTC)
    token_row = db.execute(
        select(AuthToken).where(
            AuthToken.token_hash == hash_token(raw_token.strip()),
            AuthToken.purpose == AuthTokenPurpose.PASSWORD_RESET.value,
        )
    ).scalar_one_or_none()
    if token_row is None or token_row.used_at is not None or token_row.expires_at < now:
        raise ValidationFailedError(
            "Password reset token is invalid or expired.",
            code="invalid_auth_token",
        )

    user = db.execute(select(User).where(User.id == token_row.user_id)).scalar_one_or_none()
    if user is None or not user.is_active:
        raise ValidationFailedError(
            "Password reset token is invalid or expired.",
            code="invalid_auth_token",
        )

    token_row.used_at = now
    user.password_hash = hash_password(new_password)
    # Revoke all active refresh tokens on password change (docs/07 §5.2).
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    db.commit()


def update_user_profile(db: Session, *, user: User, display_name: str) -> User:
    """Update current user's display name."""
    cleaned = display_name.strip()
    if not cleaned:
        raise ValidationFailedError("Display name is required.", code="invalid_display_name")
    user.display_name = cleaned[:100]
    db.commit()
    db.refresh(user)
    return user
