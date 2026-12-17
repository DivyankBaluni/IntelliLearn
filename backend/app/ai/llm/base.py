"""LLM provider protocol, result types, and domain exceptions (docs/05 §2.1)."""

from dataclasses import dataclass
from typing import Any, Literal, Protocol, runtime_checkable


@dataclass(frozen=True)
class ChatMessage:
    """A single chat turn passed to an LLM provider."""

    role: Literal["system", "user", "assistant"]
    content: str


@dataclass(frozen=True)
class LLMResult:
    """Standardized response returned by every LLMProvider adapter."""

    text: str
    parsed: dict[str, Any] | None
    input_tokens: int | None
    output_tokens: int | None
    latency_ms: int
    provider: str
    model: str


class LLMError(Exception):
    """Base error for LLM provider and structured-output failures."""

    error_code: str = "llm_unavailable"

    def __init__(self, message: str, *, reason: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.reason = reason


class LLMNotConfigured(LLMError):  # noqa: N818
    """Raised when no usable LLM provider/key is configured (maps to 503)."""

    error_code = "llm_not_configured"


class LLMTimeout(LLMError):  # noqa: N818
    """Raised when an upstream LLM request times out (maps to 502)."""


class LLMRateLimited(LLMError):  # noqa: N818
    """Raised when an upstream LLM provider rate-limits the request (maps to 502)."""


class LLMUpstreamError(LLMError):
    """Raised on upstream LLM HTTP/SDK failures (maps to 502)."""


class LLMAuthenticationError(LLMUpstreamError):  # noqa: N818
    """Raised when the configured provider API key is invalid or revoked (maps to 502)."""

    error_code = "llm_auth_failed"


class LLMContentBlocked(LLMError):  # noqa: N818
    """Raised when the provider blocks output due to safety/content filters (maps to 502)."""


class LLMInvalidOutput(LLMError):  # noqa: N818
    """Raised when LLM output fails JSON/schema/domain validation after repairs (maps to 502)."""

    error_code = "llm_invalid_output"


@runtime_checkable
class LLMProvider(Protocol):
    """Protocol implemented by FakeLLMProvider and any future real provider adapter."""

    name: str
    model: str

    def generate_text(
        self,
        *,
        system: str,
        messages: list[ChatMessage],
        temperature: float,
        max_output_tokens: int,
        timeout_s: float,
    ) -> LLMResult: ...

    def generate_structured(
        self,
        *,
        system: str,
        messages: list[ChatMessage],
        json_schema: dict[str, Any],
        temperature: float,
        max_output_tokens: int,
        timeout_s: float,
    ) -> LLMResult: ...
