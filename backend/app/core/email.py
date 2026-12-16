"""Email delivery abstraction with SMTP support and safe dev/test outbox."""

from __future__ import annotations

import re
import smtplib
import threading
from dataclasses import dataclass, field
from datetime import UTC, datetime
from email.message import EmailMessage as StdEmailMessage

from app.core.config import Settings
from app.core.errors import ServiceUnavailableError
from app.core.logging import get_logger

logger = get_logger(__name__)

_OUTBOX_LOCK = threading.Lock()
_DEV_OUTBOX: list[EmailMessage] = []
_TOKEN_RE = re.compile(r"token=([A-Za-z0-9_\-]+)")
_LINK_RE = re.compile(r"(https?://[^\s]+)")


@dataclass(frozen=True)
class EmailMessage:
    """Plain-text transactional email payload."""

    to_email: str
    subject: str
    body_text: str
    created_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())


def is_local_outbox_active(settings: Settings) -> bool:
    """Return True only in non-production environments when SMTP is unconfigured."""
    return settings.environment != "production" and not bool(settings.smtp_host)


def get_dev_outbox() -> list[EmailMessage]:
    """Return captured dev/test emails (newest last)."""
    with _OUTBOX_LOCK:
        return list(_DEV_OUTBOX)


def list_dev_outbox_items(
    settings: Settings,
    *,
    email: str | None = None,
    limit: int = 5,
) -> list[dict[str, str | None]]:
    """Return parsed non-production dev outbox records (newest first)."""
    if not is_local_outbox_active(settings):
        return []
    target = email.strip().lower() if email and email.strip() else None
    items: list[dict[str, str | None]] = []
    for msg in reversed(get_dev_outbox()):
        if target and msg.to_email.strip().lower() != target:
            continue
        tok_match = _TOKEN_RE.search(msg.body_text)
        link_match = _LINK_RE.search(msg.body_text)
        items.append(
            {
                "to_email": msg.to_email,
                "subject": msg.subject,
                "token": tok_match.group(1) if tok_match else None,
                "verification_link": link_match.group(1) if link_match else None,
                "created_at": msg.created_at,
            }
        )
        if len(items) >= limit:
            break
    return items


def clear_dev_outbox() -> None:
    """Clear captured dev/test emails."""
    with _OUTBOX_LOCK:
        _DEV_OUTBOX.clear()


def _append_local_outbox_file(settings: Settings, message: EmailMessage) -> None:
    """Write captured dev/test email to a gitignored local file for manual testing."""
    if settings.environment == "production":
        return
    try:
        outbox_path = settings.resolved_data_dir / "tmp" / "dev_outbox.txt"
        outbox_path.parent.mkdir(parents=True, exist_ok=True)
        entry = (
            f"=== {message.created_at} ===\n"
            f"To: {message.to_email}\n"
            f"Subject: {message.subject}\n\n"
            f"{message.body_text.rstrip()}\n\n"
        )
        with outbox_path.open("a", encoding="utf-8") as fh:
            fh.write(entry)
    except OSError:
        logger.warning("dev_outbox_file_write_failed")


def send_email(settings: Settings, message: EmailMessage) -> None:
    """Send an email via SMTP when configured, or capture in the safe dev/test outbox."""
    if settings.smtp_host:
        mime = StdEmailMessage()
        mime["From"] = settings.smtp_from_email
        mime["To"] = message.to_email
        mime["Subject"] = message.subject
        mime.set_content(message.body_text)
        try:
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as server:
                server.starttls()
                if settings.smtp_user:
                    server.login(settings.smtp_user, settings.smtp_password.get_secret_value())
                server.send_message(mime)
        except (smtplib.SMTPException, OSError) as exc:
            logger.error("email_delivery_failed", error_type=type(exc).__name__)
            raise ServiceUnavailableError(
                "Unable to deliver verification email through SMTP right now. "
                "Please try Resend verification again shortly.",
                code="email_delivery_failed",
            ) from exc
        logger.info("email_sent_smtp", subject=message.subject)
        return

    if settings.environment == "production":
        logger.error("email_delivery_not_configured")
        raise ServiceUnavailableError(
            "Email delivery service is not configured.",
            code="email_delivery_not_configured",
        )

    with _OUTBOX_LOCK:
        _DEV_OUTBOX.append(message)
        if len(_DEV_OUTBOX) > 200:
            del _DEV_OUTBOX[:-200]
        _append_local_outbox_file(settings, message)
    logger.info("email_captured_dev_outbox", subject=message.subject)
