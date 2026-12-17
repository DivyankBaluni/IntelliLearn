"""Users and authentication routers (SYS-2, AUTH-*)."""

from fastapi import APIRouter, Cookie, Depends, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.email import is_local_outbox_active, list_dev_outbox_items
from app.core.errors import ConflictError, NotFoundError
from app.core.security import auth_rate_limit, get_current_user, limiter
from app.modules.users.byok import (
    delete_user_llm_key,
    get_user_llm_key_status,
    save_user_llm_key,
    verify_user_llm_key,
)
from app.modules.users.models import User
from app.modules.users.schemas import (
    AuthModeOut,
    AuthSessionOut,
    DevOutboxItemOut,
    DevOutboxOut,
    EmailActionRequest,
    LoginRequest,
    MessageOut,
    RegisterOut,
    RegisterRequest,
    ResetPasswordRequest,
    UserLLMKeySaveRequest,
    UserLLMKeyStatusOut,
    UserLLMKeyTestOut,
    UserLLMKeyTestRequest,
    UserOut,
    UserUpdate,
    VerifyEmailRequest,
)
from app.modules.users.service import (
    authenticate_user,
    logout_session,
    refresh_session_tokens,
    register_user,
    request_password_reset,
    resend_verification_email,
    reset_password,
    update_user_profile,
    verify_email_token,
)

REFRESH_COOKIE_NAME = "intellilearn_refresh"
REFRESH_COOKIE_PATH = "/api/v1/auth"

router = APIRouter(prefix="/api/v1/users", tags=["users"])
auth_router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


def _set_refresh_cookie(response: Response, raw_token: str, settings: Settings) -> None:
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=raw_token,
        max_age=settings.jwt_refresh_ttl_days * 86400,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
        path=REFRESH_COOKIE_PATH,
    )


def _clear_refresh_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        key=REFRESH_COOKIE_NAME,
        path=REFRESH_COOKIE_PATH,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
    )


def _require_jwt_mode(settings: Settings) -> None:
    if settings.auth_mode != "jwt":
        raise ConflictError(
            "Multi-user authentication endpoints require AUTH_MODE=jwt.",
            code="auth_mode_single_user",
        )


@router.get("/me", response_model=UserOut)
def read_current_user(
    current_user: User = Depends(get_current_user),  # noqa: B008
) -> UserOut:
    """Return the authenticated user's profile (SYS-2)."""
    return UserOut.model_validate(current_user)


@router.patch("/me", response_model=UserOut)
def patch_current_user(
    body: UserUpdate,
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
) -> UserOut:
    """Update the authenticated user's profile."""
    updated = update_user_profile(db, user=current_user, display_name=body.display_name)
    return UserOut.model_validate(updated)


@router.get("/me/llm-key", response_model=UserLLMKeyStatusOut)
def read_user_llm_key_status(
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
) -> UserLLMKeyStatusOut:
    """Return safe BYOK status metadata for the authenticated user's Groq API key."""
    return get_user_llm_key_status(db, current_user)


@router.put("/me/llm-key", response_model=UserLLMKeyStatusOut)
def upsert_user_llm_key(
    body: UserLLMKeySaveRequest,
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
    settings: Settings = Depends(get_settings),  # noqa: B008
) -> UserLLMKeyStatusOut:
    """Encrypt and store (or replace) the authenticated user's Groq API key."""
    return save_user_llm_key(db, current_user, raw_api_key=body.api_key, settings=settings)


@router.post("/me/llm-key/test", response_model=UserLLMKeyTestOut)
def verify_user_llm_key_endpoint(
    body: UserLLMKeyTestRequest,
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
    settings: Settings = Depends(get_settings),  # noqa: B008
) -> UserLLMKeyTestOut:
    """Test a candidate or stored Groq API key for the authenticated user."""
    return verify_user_llm_key(db, current_user, settings=settings, raw_api_key=body.api_key)


@router.delete("/me/llm-key", status_code=status.HTTP_204_NO_CONTENT)
def remove_user_llm_key(
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
) -> None:
    """Remove the authenticated user's stored Groq API key."""
    delete_user_llm_key(db, current_user)


@auth_router.get("/mode", response_model=AuthModeOut)
def get_auth_mode(settings: Settings = Depends(get_settings)) -> AuthModeOut:  # noqa: B008
    """Return public authentication mode configuration."""
    return AuthModeOut(
        auth_mode=settings.auth_mode,
        allow_registration=settings.allow_registration,
        email_verification_required=settings.email_verification_required,
        email_delivery_mode="local_outbox" if is_local_outbox_active(settings) else "smtp",
    )


@auth_router.get("/dev-outbox", response_model=DevOutboxOut)
def get_auth_dev_outbox(
    email: str | None = Query(default=None, max_length=254),  # noqa: B008
    settings: Settings = Depends(get_settings),  # noqa: B008
) -> DevOutboxOut:
    """Return captured local verification links/tokens ONLY when non-prod local outbox is active."""
    _require_jwt_mode(settings)
    if not is_local_outbox_active(settings):
        raise NotFoundError("Not found.", code="not_found")
    rows = list_dev_outbox_items(settings, email=email, limit=5)
    return DevOutboxOut(items=[DevOutboxItemOut.model_validate(item) for item in rows])


@auth_router.post("/register", response_model=RegisterOut, status_code=status.HTTP_201_CREATED)
@limiter.limit(auth_rate_limit)
def register(
    request: Request,
    response: Response,
    body: RegisterRequest,
    db: Session = Depends(get_db),  # noqa: B008
    settings: Settings = Depends(get_settings),  # noqa: B008
) -> RegisterOut:
    """Register a new user account."""
    _ = (request, response)
    _require_jwt_mode(settings)
    return register_user(
        db,
        settings,
        email=body.email,
        display_name=body.display_name,
        password=body.password,
    )


@auth_router.post("/verify-email", response_model=MessageOut)
def verify_email(
    body: VerifyEmailRequest,
    db: Session = Depends(get_db),  # noqa: B008
    settings: Settings = Depends(get_settings),  # noqa: B008
) -> MessageOut:
    """Verify an email address using a one-time token."""
    _require_jwt_mode(settings)
    verify_email_token(db, raw_token=body.token)
    return MessageOut(message="Email verified successfully. You can now sign in.")


@auth_router.post("/resend-verification", response_model=MessageOut)
@limiter.limit(auth_rate_limit)
def resend_verification(
    request: Request,
    response: Response,
    body: EmailActionRequest,
    db: Session = Depends(get_db),  # noqa: B008
    settings: Settings = Depends(get_settings),  # noqa: B008
) -> MessageOut:
    """Resend email verification link (always returns generic success)."""
    _ = (request, response)
    _require_jwt_mode(settings)
    resend_verification_email(db, settings, email=body.email)
    return MessageOut(
        message="If an unverified account exists for that email, a verification link has been sent."
    )


@auth_router.post("/login", response_model=AuthSessionOut)
@limiter.limit(auth_rate_limit)
def login(
    request: Request,
    response: Response,
    body: LoginRequest,
    db: Session = Depends(get_db),  # noqa: B008
    settings: Settings = Depends(get_settings),  # noqa: B008
) -> AuthSessionOut:
    """Authenticate with email and password, issuing JWT + HttpOnly refresh cookie."""
    _ = request
    _require_jwt_mode(settings)
    session_out, raw_refresh = authenticate_user(
        db, settings, email=body.email, password=body.password
    )
    _set_refresh_cookie(response, raw_refresh, settings)
    return session_out


@auth_router.post("/refresh", response_model=AuthSessionOut)
def refresh(
    response: Response,
    refresh_cookie: str | None = Cookie(default=None, alias=REFRESH_COOKIE_NAME),
    db: Session = Depends(get_db),  # noqa: B008
    settings: Settings = Depends(get_settings),  # noqa: B008
) -> AuthSessionOut:
    """Rotate refresh cookie and issue a fresh JWT access token."""
    _require_jwt_mode(settings)
    session_out, new_raw = refresh_session_tokens(db, settings, raw_refresh_token=refresh_cookie)
    _set_refresh_cookie(response, new_raw, settings)
    return session_out


@auth_router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    response: Response,
    refresh_cookie: str | None = Cookie(default=None, alias=REFRESH_COOKIE_NAME),
    db: Session = Depends(get_db),  # noqa: B008
    settings: Settings = Depends(get_settings),  # noqa: B008
) -> None:
    """Revoke refresh token family and clear cookie."""
    _require_jwt_mode(settings)
    logout_session(db, raw_refresh_token=refresh_cookie)
    _clear_refresh_cookie(response, settings)


@auth_router.post("/forgot-password", response_model=MessageOut)
@limiter.limit(auth_rate_limit)
def forgot_password(
    request: Request,
    response: Response,
    body: EmailActionRequest,
    db: Session = Depends(get_db),  # noqa: B008
    settings: Settings = Depends(get_settings),  # noqa: B008
) -> MessageOut:
    """Request a password reset email (always returns generic success)."""
    _ = (request, response)
    _require_jwt_mode(settings)
    request_password_reset(db, settings, email=body.email)
    return MessageOut(
        message="If an account exists for that email, a password reset link has been sent."
    )


@auth_router.post("/reset-password", response_model=MessageOut)
@limiter.limit(auth_rate_limit)
def reset_password_endpoint(
    request: Request,
    response: Response,
    body: ResetPasswordRequest,
    db: Session = Depends(get_db),  # noqa: B008
    settings: Settings = Depends(get_settings),  # noqa: B008
) -> MessageOut:
    """Reset password using a one-time reset token."""
    _ = (request, response)
    _require_jwt_mode(settings)
    reset_password(db, raw_token=body.token, new_password=body.new_password)
    return MessageOut(message="Password updated successfully. Please sign in.")
