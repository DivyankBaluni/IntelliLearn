"""Groq OpenAI-compatible Chat Completions adapter using httpx + tenacity (D-01)."""

from __future__ import annotations

import copy
import json
import time
from typing import Any

import httpx
from pydantic import SecretStr
from tenacity import (
    Retrying,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential_jitter,
)

from app.ai.llm.base import (
    ChatMessage,
    LLMAuthenticationError,
    LLMContentBlocked,
    LLMError,
    LLMRateLimited,
    LLMResult,
    LLMTimeout,
    LLMUpstreamError,
)
from app.core.logging import get_logger

logger = get_logger(__name__)

_DEFAULT_GROQ_BASE_URL = "https://api.groq.com/openai/v1"


class _RetryableUpstreamError(LLMUpstreamError):
    """Internal marker for 5xx / transport errors eligible for bounded retry."""


def normalize_strict_json_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Ensure every object node has `additionalProperties: false` and all properties required."""
    normalized = copy.deepcopy(schema)

    def _visit(node: Any) -> None:
        if isinstance(node, list):
            for item in node:
                _visit(item)
            return
        if not isinstance(node, dict):
            return

        props = node.get("properties")
        if node.get("type") == "object" or isinstance(props, dict):
            node["additionalProperties"] = False
            if isinstance(props, dict):
                node["required"] = list(props.keys())
                for prop_schema in props.values():
                    _visit(prop_schema)

        for key in ("$defs", "definitions"):
            defs = node.get(key)
            if isinstance(defs, dict):
                for def_schema in defs.values():
                    _visit(def_schema)

        if "items" in node:
            _visit(node["items"])
        for combiner in ("anyOf", "allOf", "oneOf"):
            if combiner in node:
                _visit(node[combiner])

    _visit(normalized)
    return normalized


class GroqProvider:
    """Groq LLMProvider implementation using httpx and bounded tenacity retries."""

    def __init__(
        self,
        *,
        api_key: SecretStr,
        model: str,
        max_retries: int = 2,
        base_url: str = _DEFAULT_GROQ_BASE_URL,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.name = "groq"
        self.model = model
        self._api_key = api_key
        self._max_retries = max(0, max_retries)
        self._base_url = base_url.rstrip("/")
        self._transport = transport

    @staticmethod
    def _is_reasoning_model(model: str) -> bool:
        return model.startswith("openai/gpt-oss")

    def _build_payload(
        self,
        *,
        system: str,
        messages: list[ChatMessage],
        temperature: float,
        max_output_tokens: int,
        json_schema: dict[str, Any] | None,
    ) -> dict[str, Any]:
        api_messages: list[dict[str, str]] = [{"role": "system", "content": system}]
        for msg in messages:
            api_messages.append({"role": msg.role, "content": msg.content})

        payload: dict[str, Any] = {
            "model": self.model,
            "messages": api_messages,
            "temperature": temperature,
            "max_completion_tokens": max_output_tokens,
        }
        if self._is_reasoning_model(self.model):
            payload["reasoning_effort"] = "low"
            payload["include_reasoning"] = False

        if json_schema is not None:
            schema_title = str(json_schema.get("title") or "StructuredOutput")
            payload["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": schema_title,
                    "strict": True,
                    "schema": normalize_strict_json_schema(json_schema),
                },
            }
        return payload

    def _post_once(self, payload: dict[str, Any], timeout_s: float) -> dict[str, Any]:
        headers = {
            "Authorization": f"Bearer {self._api_key.get_secret_value()}",
            "Content-Type": "application/json",
        }
        url = f"{self._base_url}/chat/completions"

        try:
            with httpx.Client(timeout=timeout_s, transport=self._transport) as client:
                response = client.post(url, headers=headers, json=payload)
        except httpx.TimeoutException as exc:
            raise LLMTimeout("Groq request timed out.") from exc
        except httpx.HTTPError as exc:
            raise _RetryableUpstreamError("Groq transport error.") from exc

        status = response.status_code
        if status in (401, 403):
            raise LLMAuthenticationError(
                "Your configured Groq API key was rejected (invalid or revoked). "
                "Please update it in Setup."
            )
        if status == 429:
            raise LLMRateLimited("Groq rate limit exceeded.")
        if 500 <= status < 600:
            raise _RetryableUpstreamError(f"Groq upstream server error (HTTP {status}).")
        if status >= 400:
            # Check safely for content-filter / safety block without logging or forwarding raw body
            reason: str | None = None
            try:
                err_body = response.json()
                err_code = str(err_body.get("error", {}).get("code", "")).lower()
                err_type = str(err_body.get("error", {}).get("type", "")).lower()
                if "content_filter" in err_code or "safety" in err_type or "blocked" in err_code:
                    reason = "content_filter"
            except Exception:
                err_body = None
            if reason is not None:
                raise LLMContentBlocked("Groq blocked the response.", reason=reason)
            raise LLMUpstreamError(f"Groq rejected the request (HTTP {status}).")

        try:
            data = response.json()
        except ValueError as exc:
            raise LLMUpstreamError("Groq returned invalid JSON response.") from exc
        if not isinstance(data, dict):
            raise LLMUpstreamError("Groq returned unexpected response shape.")
        return data

    def _execute(
        self,
        *,
        system: str,
        messages: list[ChatMessage],
        temperature: float,
        max_output_tokens: int,
        timeout_s: float,
        json_schema: dict[str, Any] | None,
    ) -> LLMResult:
        if timeout_s <= 0:
            raise LLMError("timeout_s must be positive.")

        payload = self._build_payload(
            system=system,
            messages=messages,
            temperature=temperature,
            max_output_tokens=max_output_tokens,
            json_schema=json_schema,
        )

        start = time.perf_counter()
        retrying = Retrying(
            stop=stop_after_attempt(self._max_retries + 1),
            wait=wait_exponential_jitter(multiplier=0.5, max=8.0),
            retry=retry_if_exception_type((LLMTimeout, LLMRateLimited, _RetryableUpstreamError)),
            reraise=True,
        )
        data = retrying(self._post_once, payload, timeout_s)
        latency_ms = max(1, round((time.perf_counter() - start) * 1000))

        choices = data.get("choices")
        if not isinstance(choices, list) or not choices:
            raise LLMUpstreamError("Groq response missing choices.")

        first = choices[0]
        if not isinstance(first, dict):
            raise LLMUpstreamError("Groq response choice has invalid shape.")
        if first.get("finish_reason") == "content_filter":
            raise LLMContentBlocked("Groq blocked the response.", reason="content_filter")

        msg = first.get("message")
        content = msg.get("content") if isinstance(msg, dict) else None
        if not isinstance(content, str):
            raise LLMUpstreamError("Groq response missing message content.")

        raw_usage = data.get("usage")
        usage: dict[str, Any] = raw_usage if isinstance(raw_usage, dict) else {}
        in_tok = usage.get("prompt_tokens")
        out_tok = usage.get("completion_tokens")
        model_used = str(data.get("model") or self.model)

        parsed: dict[str, Any] | None = None
        if json_schema is not None:
            try:
                maybe_obj = json.loads(content)
                if isinstance(maybe_obj, dict):
                    parsed = maybe_obj
            except json.JSONDecodeError:
                parsed = None

        logger.info(
            "llm_provider_call",
            provider=self.name,
            model=model_used,
            structured=(json_schema is not None),
            input_tokens=int(in_tok) if isinstance(in_tok, int) else None,
            output_tokens=int(out_tok) if isinstance(out_tok, int) else None,
            latency_ms=latency_ms,
        )

        return LLMResult(
            text=content,
            parsed=parsed,
            input_tokens=int(in_tok) if isinstance(in_tok, int) else None,
            output_tokens=int(out_tok) if isinstance(out_tok, int) else None,
            latency_ms=latency_ms,
            provider=self.name,
            model=model_used,
        )

    def generate_text(
        self,
        *,
        system: str,
        messages: list[ChatMessage],
        temperature: float,
        max_output_tokens: int,
        timeout_s: float,
    ) -> LLMResult:
        """Generate unstructured text via Groq Chat Completions."""
        return self._execute(
            system=system,
            messages=messages,
            temperature=temperature,
            max_output_tokens=max_output_tokens,
            timeout_s=timeout_s,
            json_schema=None,
        )

    def generate_structured(
        self,
        *,
        system: str,
        messages: list[ChatMessage],
        json_schema: dict[str, Any],
        temperature: float,
        max_output_tokens: int,
        timeout_s: float,
    ) -> LLMResult:
        """Generate strict JSON Schema output via Groq Chat Completions."""
        return self._execute(
            system=system,
            messages=messages,
            temperature=temperature,
            max_output_tokens=max_output_tokens,
            timeout_s=timeout_s,
            json_schema=json_schema,
        )

    def test_connection(self, timeout_s: float = 10.0) -> tuple[bool, str]:
        """Verify API key validity against Groq's /models endpoint without leaking credentials."""
        headers = {"Authorization": f"Bearer {self._api_key.get_secret_value()}"}
        url = f"{self._base_url}/models"
        try:
            with httpx.Client(timeout=timeout_s, transport=self._transport) as client:
                response = client.get(url, headers=headers)
        except httpx.TimeoutException:
            return False, "Connection to Groq timed out. Please try again."
        except httpx.HTTPError:
            return False, "Unable to reach Groq right now. Please check network connectivity."

        if response.status_code == 200:
            return True, "Connection to Groq verified successfully."
        if response.status_code in (401, 403):
            return False, "Groq rejected the API key. Check that the key is active and valid."
        if response.status_code == 429:
            return False, "Groq rate limit reached while testing the key. Please retry shortly."
        return False, f"Groq returned unexpected status (HTTP {response.status_code})."
