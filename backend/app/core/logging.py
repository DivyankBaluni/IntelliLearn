"""Structured JSON logging with secret redaction and truncation."""

import logging
import re
from collections.abc import MutableMapping
from typing import Any

import structlog

_SENSITIVE_KEY_RE = re.compile(
    r"(?i)(authorization|api[_-]?key|secret|password|token|cookie|database_url|dsn)"
)
_GROQ_KEY_VALUE_RE = re.compile(r"gsk_[A-Za-z0-9_-]{8,}")
_MAX_STR_LEN = 200


def _redact_value(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            k: "[REDACTED]" if _SENSITIVE_KEY_RE.search(str(k)) else _redact_value(v)
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [_redact_value(item) for item in value]
    if isinstance(value, str):
        redacted = _GROQ_KEY_VALUE_RE.sub("[REDACTED]", value)
        if len(redacted) > _MAX_STR_LEN:
            return redacted[:_MAX_STR_LEN] + "...[truncated]"
        return redacted
    return value


def redact_sensitive_processor(
    _logger: Any, _method_name: str, event_dict: MutableMapping[str, Any]
) -> MutableMapping[str, Any]:
    """Mask sensitive keys and truncate long strings before log serialisation."""
    sanitized: dict[str, Any] = {}
    for key, val in event_dict.items():
        if _SENSITIVE_KEY_RE.search(str(key)):
            sanitized[key] = "[REDACTED]"
        else:
            sanitized[key] = _redact_value(val)
    return sanitized


def configure_logging(log_level: str = "INFO") -> None:
    """Configure structlog JSON logging and stdlib logging level."""
    level = getattr(logging, log_level.upper(), logging.INFO)
    logging.basicConfig(level=level, format="%(message)s")

    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.stdlib.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            redact_sensitive_processor,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(level),
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=False,
    )


def get_logger(name: str) -> Any:
    """Return a bound structlog logger."""
    return structlog.get_logger(module=name)
