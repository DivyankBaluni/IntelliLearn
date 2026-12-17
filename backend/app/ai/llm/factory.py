"""LLM provider factory (env-swappable; D-01 locked to Groq + FakeLLMProvider)."""

from __future__ import annotations

import httpx
from pydantic import SecretStr

from app.ai.llm.base import LLMNotConfigured, LLMProvider
from app.ai.llm.providers.fake import FakeLLMProvider
from app.ai.llm.providers.groq import GroqProvider
from app.core.config import _LLM_PLACEHOLDER, Settings

_DEFAULT_GROQ_MODEL = "openai/gpt-oss-120b"


def get_llm_provider(
    settings: Settings,
    *,
    api_key_override: SecretStr | None = None,
    transport: httpx.BaseTransport | None = None,
) -> LLMProvider:
    """Resolve the configured LLMProvider from Settings (or an explicit per-user key override)."""
    if settings.llm_provider == "fake":
        if settings.environment == "production":
            raise LLMNotConfigured("FakeLLMProvider is not allowed in production.")
        return FakeLLMProvider()

    if settings.llm_provider == "groq":
        if api_key_override is not None:
            raw_key = api_key_override.get_secret_value().strip()
            if not raw_key or raw_key == _LLM_PLACEHOLDER:
                raise LLMNotConfigured("Groq API key is missing.")
            model = settings.llm_model.strip()
            if not model or model == _LLM_PLACEHOLDER:
                model = _DEFAULT_GROQ_MODEL
            return GroqProvider(
                api_key=SecretStr(raw_key),
                model=model,
                max_retries=settings.llm_max_retries,
                transport=transport,
            )

        if not settings.llm_configured:
            raise LLMNotConfigured(
                f"LLM provider '{settings.llm_provider}' is missing API key or model configuration."
            )
        return GroqProvider(
            api_key=settings.llm_api_key,
            model=settings.llm_model,
            max_retries=settings.llm_max_retries,
            transport=transport,
        )

    raise LLMNotConfigured(
        f"LLM provider '{settings.llm_provider}' is not enabled (D-01 locked to 'groq')."
    )
