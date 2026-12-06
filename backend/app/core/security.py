"""Authentication, single-user dependency, and compensating HTTP security controls."""

from collections.abc import Awaitable, Callable
from urllib.parse import urlparse

from fastapi import Depends, FastAPI, Request, Response, status
from fastapi.responses import JSONResponse
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address
from sqlalchemy.orm import Session
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.errors import UnauthorizedError, error_envelope
from app.core.logging import get_logger
from app.modules.users.models import User
from app.modules.users.service import ensure_single_user

logger = get_logger(__name__)

_STATE_CHANGING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
_CLIENT_HEADER = "X-IntelliLearn-Client"
_CLIENT_HEADER_VALUE = "web"

limiter = Limiter(key_func=get_remote_address, headers_enabled=True)


def llm_rate_limit() -> str:
    """Dynamic rate-limit string for LLM-backed endpoints (docs/07 §7.5)."""
    return f"{get_settings().rate_limit_llm_per_minute}/minute"


def get_current_user(
    db: Session = Depends(get_db),  # noqa: B008
    settings: Settings = Depends(get_settings),  # noqa: B008
) -> User:
    """Resolve the active user (single_user in MVP; jwt in Phase 8)."""
    if settings.auth_mode == "single_user":
        return ensure_single_user(db, settings)
    raise UnauthorizedError("Authentication required.")


def _allowed_hosts(settings: Settings) -> list[str]:
    hosts = ["localhost", "127.0.0.1", "[::1]"]
    if settings.environment == "test":
        hosts.append("testserver")
    return hosts


def _is_origin_allowed(origin: str, request: Request, settings: Settings) -> bool:
    if origin in settings.cors_origins_list:
        return True
    parsed_origin = urlparse(origin)
    host_header = request.headers.get("host", "")
    return bool(parsed_origin.netloc and host_header and parsed_origin.netloc == host_header)


def register_security_middleware(app: FastAPI, settings: Settings) -> None:
    """Register TrustedHostMiddleware, rate-limit handler, and single-user Origin/client guards."""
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
        if (
            settings.auth_mode == "single_user"
            and request.method in _STATE_CHANGING_METHODS
            and request.url.path.startswith("/api/")
        ):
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
