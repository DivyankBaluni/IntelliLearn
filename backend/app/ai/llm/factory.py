"""LLM provider factory (env-swappable; D-01 locked to Groq + FakeLLMProvider)."""

from app.ai.llm.base import LLMNotConfigured, LLMProvider
from app.ai.llm.providers.fake import FakeLLMProvider
from app.ai.llm.providers.groq import GroqProvider
from app.core.config import Settings


def get_llm_provider(settings: Settings) -> LLMProvider:
    """Resolve the configured LLMProvider from Settings."""
    if settings.llm_provider == "fake":
        if settings.environment == "production":
            raise LLMNotConfigured("FakeLLMProvider is not allowed in production.")
        return FakeLLMProvider()

    if not settings.llm_configured:
        raise LLMNotConfigured(
            f"LLM provider '{settings.llm_provider}' is missing API key or model configuration."
        )

    if settings.llm_provider == "groq":
        return GroqProvider(
            api_key=settings.llm_api_key,
            model=settings.llm_model,
            max_retries=settings.llm_max_retries,
        )

    raise LLMNotConfigured(
        f"LLM provider '{settings.llm_provider}' is not enabled (D-01 locked to 'groq')."
    )
