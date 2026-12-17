"""Authentication, password hashing, JWT helpers, and HTTP security controls."""

from __future__ import annotations

import hashlib
import secrets
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from urllib.parse import urlparse

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import Depends, FastAPI, Header, Request, Response, status
from fastapi.responses import JSONResponse
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.core.config import _JWT_PLACEHOLDER, Settings, get_settings
from app.core.db import get_db
from app.core.errors import ForbiddenError, UnauthorizedError, ValidationFailedError, error_envelope
from app.core.logging import get_logger
from app.modules.users.models import User

logger = get_logger(__name__)

_STATE_CHANGING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
_CLIENT_HEADER = "X-IntelliLearn-Client"
_CLIENT_HEADER_VALUE = "web"
_COOKIE_AUTH_PATHS = frozenset({"/api/v1/auth/refresh", "/api/v1/auth/logout"})

_PASSWORD_HASHER = PasswordHasher()

# Bundled common-password blocklist (lowercase) per docs/07 §5.2.
_COMMON_PASSWORDS = frozenset(
    {
        "password1234",
        "123456789012",
        "qwertyuiop12",
        "admin1234567",
        "letmein12345",
        "welcome12345",
        "intellilearn",
        "intellilearn1",
        "changeme1234",
        "password12345",
    }
)

limiter = Limiter(key_func=get_remote_address, headers_enabled=True)


def llm_rate_limit() -> str:
    """Dynamic rate-limit string for LLM-backed endpoints (docs/07 §7.5)."""
    return f"{get_settings().rate_limit_llm_per_minute}/minute"


def auth_rate_limit() -> str:
    """Rate-limit string for sensitive authentication endpoints."""
    settings = get_settings()
    if settings.environment == "test":
        return "200/minute"
    return "5/15minute"


def validate_password_strength(password: str) -> None:
    """Enforce password length (12..128) and reject trivial/common passwords."""
    if len(password) < 12:
        raise ValidationFailedError(
            "Password must be at least 12 characters long.",
            code="weak_password",
        )
    if len(password) > 128:
        raise ValidationFailedError(
            "Password must not exceed 128 characters.",
            code="weak_password",
        )
    lowered = password.strip().lower()
    if lowered in _COMMON_PASSWORDS or len(set(lowered)) < 4:
        raise ValidationFailedError(
            "Password is too common or repetitive. Choose a stronger passphrase.",
            code="weak_password",
        )


def hash_password(password: str) -> str:
    """Hash a plaintext password using argon2id."""
    return _PASSWORD_HASHER.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a password against an argon2id hash."""
    try:
        return bool(_PASSWORD_HASHER.verify(password_hash, password))
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def check_needs_rehash(password_hash: str) -> bool:
    """Return True if the stored argon2id hash parameters should be upgraded."""
    try:
        return bool(_PASSWORD_HASHER.check_needs_rehash(password_hash))
    except InvalidHashError:
        return False


def generate_opaque_token(num_bytes: int = 32) -> str:
    """Generate a URL-safe random token."""
    return secrets.token_urlsafe(num_bytes)


def hash_token(raw_token: str) -> str:
    """Return SHA-256 hex digest of an opaque token for DB storage."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _jwt_signing_key(settings: Settings) -> str:
    secret = settings.jwt_secret_key.get_secret_value()
    if secret == _JWT_PLACEHOLDER:
        if settings.environment == "production":
            raise UnauthorizedError("JWT signing key is not configured.")
        # Deterministic dev/test fallback when JWT_SECRET_KEY is not explicitly set.
        return "dev-only-insecure-fallback-key-change-in-env-32bytes"
    return secret


def create_access_token(user: User, settings: Settings) -> tuple[str, int]:
    """Create a short-lived HS256 JWT access token and return (token, expires_in_seconds)."""
    now = datetime.now(UTC)
    ttl_seconds = settings.jwt_access_ttl_minutes * 60
    exp = now + timedelta(seconds=ttl_seconds)
    payload = {
        "sub": str(user.id),
        "role": user.role,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
        "jti": str(uuid.uuid4()),
    }
    token = jwt.encode(payload, _jwt_signing_key(settings), algorithm="HS256")
    return token, ttl_seconds


def decode_access_token(token: str, settings: Settings) -> dict[str, object]:
    """Decode and validate a JWT access token."""
    try:
        decoded: dict[str, object] = jwt.decode(
            token,
            _jwt_signing_key(settings),
            algorithms=["HS256"],
            options={"require": ["sub", "exp", "iat", "jti"]},
        )
        return decoded
    except jwt.PyJWTError as exc:
        raise UnauthorizedError("Invalid or expired access token.") from exc


def get_current_user(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),  # noqa: B008
    settings: Settings = Depends(get_settings),  # noqa: B008
) -> User:
    """Resolve the active user (`single_user` or `jwt`)."""
    if settings.auth_mode == "single_user":
        if authorization and authorization.lower().startswith("bearer "):
            raise UnauthorizedError(
                "Bearer tokens are not valid in single_user mode. Set AUTH_MODE=jwt.",
                code="auth_mode_mismatch",
            )
        from app.modules.users.service import ensure_single_user

        return ensure_single_user(db, settings)

    if not authorization or not authorization.lower().startswith("bearer "):
        raise UnauthorizedError("Authentication required.")
    raw_token = authorization.split(" ", 1)[1].strip()
    if not raw_token:
        raise UnauthorizedError("Authentication required.")

    claims = decode_access_token(raw_token, settings)
    sub = claims.get("sub")
    if not isinstance(sub, str):
        raise UnauthorizedError("Invalid access token subject.")
    try:
        user_id = uuid.UUID(sub)
    except ValueError as exc:
        raise UnauthorizedError("Invalid access token subject.") from exc

    user = db.execute(select(User).where(User.id == user_id)).scalar_one_or_none()
    if user is None or not user.is_active:
        raise UnauthorizedError("User account is inactive or unavailable.")
    return user


def require_role(*roles: str) -> Callable[[User], User]:
    """Dependency factory enforcing one of the allowed user roles."""

    def _checker(current_user: User = Depends(get_current_user)) -> User:  # noqa: B008
        if current_user.role not in roles:
            raise ForbiddenError("Insufficient permissions for this action.")
        return current_user

    return _checker


def _allowed_hosts(settings: Settings) -> list[str]:
    hosts = ["localhost", "127.0.0.1", "[::1]"]
    if settings.environment == "test":
        hosts.append("testserver")
    for extra in settings.allowed_hosts_list:
        if extra not in hosts:
            hosts.append(extra)
    return hosts


def _is_origin_allowed(origin: str, request: Request, settings: Settings) -> bool:
    if origin in settings.cors_origins_list:
        return True
    parsed_origin = urlparse(origin)
    host_header = request.headers.get("host", "")
    return bool(parsed_origin.netloc and host_header and parsed_origin.netloc == host_header)


def register_security_middleware(app: FastAPI, settings: Settings) -> None:
    """Register TrustedHostMiddleware, rate-limit handler, and CSRF/Origin guards."""
    app.state.limiter = limiter

    @app.exception_handler(RateLimitExceeded)
    def handle_rate_limit_exceeded(request: Request, exc: RateLimitExceeded) -> JSONResponse:
        req_id = str(getattr(request.state, "request_id", "unknown"))
        logger.warning("rate_limit_exceeded", route=request.url.path, request_id=req_id)
        retry_after = getattr(exc, "retry_after", None)
        headers = {"Retry-After": str(retry_after if retry_after is not None else 60)}
        return JSONResponse(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            headers=headers,
            content=error_envelope(
                code="rate_limited",
                message="Rate limit exceeded. Please try again shortly.",
                details=None,
                request_id=req_id,
            ),
        )

    app.add_middleware(TrustedHostMiddleware, allowed_hosts=_allowed_hosts(settings))

    @app.middleware("http")
    async def csrf_and_origin_guard(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        is_state_changing_api = (
            request.method in _STATE_CHANGING_METHODS and request.url.path.startswith("/api/")
        )
        enforce_guard = is_state_changing_api and (
            settings.auth_mode == "single_user" or request.url.path in _COOKIE_AUTH_PATHS
        )
        if enforce_guard:
            req_id = str(getattr(request.state, "request_id", "unknown"))
            origin = request.headers.get("origin")
            if origin is not None and not _is_origin_allowed(origin, request, settings):
                logger.warning("origin_not_allowed", route=request.url.path, request_id=req_id)
                return JSONResponse(
                    status_code=status.HTTP_403_FORBIDDEN,
                    content=error_envelope(
                        code="origin_not_allowed",
                        message="Origin is not allowed.",
                        details=None,
                        request_id=req_id,
                    ),
                )

            client_hdr = request.headers.get(_CLIENT_HEADER)
            if client_hdr != _CLIENT_HEADER_VALUE:
                logger.warning("client_header_missing", route=request.url.path, request_id=req_id)
                return JSONResponse(
                    status_code=status.HTTP_403_FORBIDDEN,
                    content=error_envelope(
                        code="origin_not_allowed",
                        message=f"Missing or invalid {_CLIENT_HEADER} header.",
                        details=None,
                        request_id=req_id,
                    ),
                )

        return await call_next(request)
