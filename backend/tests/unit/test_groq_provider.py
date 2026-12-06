"""Unit and mocked HTTP tests for GroqProvider (D-01) and /health llm_configured."""

from __future__ import annotations

import json
import os
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy.orm import Session

from app.ai.llm.base import (
    ChatMessage,
    LLMContentBlocked,
    LLMInvalidOutput,
    LLMRateLimited,
    LLMTimeout,
    LLMUpstreamError,
)
from app.ai.llm.factory import get_llm_provider
from app.ai.llm.providers.groq import GroqProvider, normalize_strict_json_schema
from app.ai.llm.structured import parse_and_validate
from app.ai.validators.answer_validator import QAOutput, validate_qa_output
from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.main import create_app


def _groq_ok_payload(content: str, *, model: str = "openai/gpt-oss-120b") -> dict[str, object]:
    return {
        "id": "chatcmpl-test",
        "model": model,
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": content},
                "finish_reason": "stop",
            }
        ],
        "usage": {"prompt_tokens": 120, "completion_tokens": 35},
    }


def test_normalize_strict_json_schema_matches_qa_output() -> None:
    schema = normalize_strict_json_schema(QAOutput.model_json_schema())
    assert schema["additionalProperties"] is False
    assert set(schema["required"]) == {"answer", "grounded", "used_sources"}


def test_groq_provider_structured_success_and_payload_contract() -> None:
    captured_payloads: list[dict[str, object]] = []
    captured_headers: list[httpx.Headers] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        captured_headers.append(request.headers)
        captured_payloads.append(json.loads(request.content.decode("utf-8")))
        body = json.dumps(
            {
                "answer": "Deadlock requires mutual exclusion [S1].",
                "grounded": True,
                "used_sources": ["S1"],
            }
        )
        return httpx.Response(200, json=_groq_ok_payload(body))

    provider = GroqProvider(
        api_key=SecretStr("gsk-test-secret-sentinel"),
        model="openai/gpt-oss-120b",
        max_retries=2,
        transport=httpx.MockTransport(_handler),
    )

    validated = parse_and_validate(
        provider,
        system="System rules",
        messages=[ChatMessage(role="user", content="What is deadlock?")],
        model_cls=QAOutput,
        json_schema=QAOutput.model_json_schema(),
        validators=[lambda out: validate_qa_output(out, valid_labels={"S1"})],
        temperature=0.2,
        max_output_tokens=500,
        timeout_s=15.0,
    )
    assert validated.data.grounded is True
    assert validated.data.used_sources == ["S1"]
    assert validated.result.provider == "groq"
    assert validated.result.input_tokens == 120
    assert validated.result.output_tokens == 35

    assert captured_headers[0]["authorization"] == "Bearer gsk-test-secret-sentinel"
    sent = captured_payloads[0]
    assert sent["model"] == "openai/gpt-oss-120b"
    assert sent["reasoning_effort"] == "low"
    assert sent["include_reasoning"] is False
    assert sent["max_completion_tokens"] == 500
    rf = sent["response_format"]
    assert isinstance(rf, dict)
    assert rf["type"] == "json_schema"
    assert rf["json_schema"]["strict"] is True


def test_groq_provider_malformed_json_triggers_bounded_repair_and_fails() -> None:
    calls = 0

    def _handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(200, json=_groq_ok_payload("not valid json"))

    provider = GroqProvider(
        api_key=SecretStr("gsk-test-secret-sentinel"),
        model="openai/gpt-oss-20b",
        max_retries=0,
        transport=httpx.MockTransport(_handler),
    )

    with pytest.raises(LLMInvalidOutput):
        parse_and_validate(
            provider,
            system="sys",
            messages=[ChatMessage(role="user", content="q")],
            model_cls=QAOutput,
            json_schema=QAOutput.model_json_schema(),
            max_repairs=1,
        )
    assert calls == 2  # 1 initial + 1 bounded repair


def test_groq_provider_retries_429_and_5xx_then_recovers_or_raises(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("time.sleep", lambda _: None)
    attempts = 0

    def _recover_after_429_and_503(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(429, json={"error": {"message": "rate limit"}})
        if attempts == 2:
            return httpx.Response(503, json={"error": {"message": "unavailable"}})
        return httpx.Response(200, json=_groq_ok_payload("Recovered text"))

    provider = GroqProvider(
        api_key=SecretStr("gsk-test-secret-sentinel"),
        model="openai/gpt-oss-120b",
        max_retries=2,
        transport=httpx.MockTransport(_recover_after_429_and_503),
    )
    res = provider.generate_text(
        system="sys",
        messages=[ChatMessage(role="user", content="hi")],
        temperature=0.2,
        max_output_tokens=100,
        timeout_s=5.0,
    )
    assert res.text == "Recovered text"
    assert attempts == 3

    # Exhausted 429 -> LLMRateLimited
    def _always_429(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"error": {"message": "rate limit"}})

    p_429 = GroqProvider(
        api_key=SecretStr("gsk-test-secret-sentinel"),
        model="openai/gpt-oss-120b",
        max_retries=1,
        transport=httpx.MockTransport(_always_429),
    )
    with pytest.raises(LLMRateLimited):
        p_429.generate_text(
            system="s",
            messages=[ChatMessage(role="user", content="hi")],
            temperature=0.2,
            max_output_tokens=50,
            timeout_s=5.0,
        )


def test_groq_provider_timeout_non_retryable_4xx_content_filter_and_secret_redaction(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("time.sleep", lambda _: None)
    sentinel = "gsk-secret-sentinel-do-not-leak"

    # 1. Timeout retries then raises LLMTimeout
    timeout_calls = 0

    def _timeout_handler(request: httpx.Request) -> httpx.Response:
        nonlocal timeout_calls
        timeout_calls += 1
        raise httpx.ReadTimeout("timed out")

    p_to = GroqProvider(
        api_key=SecretStr(sentinel),
        model="openai/gpt-oss-120b",
        max_retries=1,
        transport=httpx.MockTransport(_timeout_handler),
    )
    with pytest.raises(LLMTimeout) as exc_to:
        p_to.generate_text(
            system="s",
            messages=[ChatMessage(role="user", content="hi")],
            temperature=0.2,
            max_output_tokens=50,
            timeout_s=1.0,
        )
    assert timeout_calls == 2
    assert sentinel not in str(exc_to.value)

    # 2. Non-retryable 401 -> LLMUpstreamError in 1 call (no retry), no secret leaked
    bad_auth_calls = 0

    def _401_handler(request: httpx.Request) -> httpx.Response:
        nonlocal bad_auth_calls
        bad_auth_calls += 1
        return httpx.Response(401, json={"error": {"message": f"Invalid key {sentinel}"}})

    p_401 = GroqProvider(
        api_key=SecretStr(sentinel),
        model="openai/gpt-oss-120b",
        max_retries=2,
        transport=httpx.MockTransport(_401_handler),
    )
    with pytest.raises(LLMUpstreamError) as exc_401:
        p_401.generate_text(
            system="s",
            messages=[ChatMessage(role="user", content="hi")],
            temperature=0.2,
            max_output_tokens=50,
            timeout_s=5.0,
        )
    assert bad_auth_calls == 1
    assert sentinel not in str(exc_401.value)

    # 3. Content filter -> LLMContentBlocked
    def _filter_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "model": "openai/gpt-oss-120b",
                "choices": [
                    {
                        "index": 0,
                        "message": {"role": "assistant", "content": ""},
                        "finish_reason": "content_filter",
                    }
                ],
            },
        )

    p_cf = GroqProvider(
        api_key=SecretStr(sentinel),
        model="openai/gpt-oss-120b",
        transport=httpx.MockTransport(_filter_handler),
    )
    with pytest.raises(LLMContentBlocked):
        p_cf.generate_text(
            system="s",
            messages=[ChatMessage(role="user", content="hi")],
            temperature=0.2,
            max_output_tokens=50,
            timeout_s=5.0,
        )


def test_factory_returns_groq_and_health_distinguishes_fake_from_real(
    test_settings: Settings, db_session: Session
) -> None:
    # Fake provider -> llm_configured is False on /health
    fake_app = create_app(test_settings)
    fake_app.dependency_overrides[get_settings] = lambda: test_settings
    fake_app.dependency_overrides[get_db] = lambda: db_session
    with TestClient(fake_app, base_url="http://127.0.0.1") as client:
        h_fake = client.get("/api/v1/health").json()
        assert h_fake["llm_configured"] is False

    # Configured Groq provider -> factory returns GroqProvider, /health llm_configured is True
    groq_cfg = test_settings.model_copy(
        update={
            "llm_provider": "groq",
            "llm_model": "openai/gpt-oss-120b",
            "llm_api_key": SecretStr("gsk-configured-test-key"),
        }
    )
    provider = get_llm_provider(groq_cfg)
    assert isinstance(provider, GroqProvider)
    assert provider.model == "openai/gpt-oss-120b"

    groq_app = create_app(groq_cfg)
    groq_app.dependency_overrides[get_settings] = lambda: groq_cfg
    groq_app.dependency_overrides[get_db] = lambda: db_session
    with TestClient(groq_app, base_url="http://127.0.0.1") as client:
        h_groq = client.get("/api/v1/health").json()
        assert h_groq["llm_configured"] is True


@pytest.mark.live
@pytest.mark.skipif(
    os.environ.get("RUN_LIVE_LLM_TESTS") != "1",
    reason="Opt-in live LLM smoke test (set RUN_LIVE_LLM_TESTS=1)",
)
def test_groq_live_smoke_eval_set() -> None:
    """Opt-in live smoke test against Groq using configured .env settings."""
    settings = get_settings()
    assert settings.llm_provider == "groq"
    assert settings.llm_configured is True
    provider = get_llm_provider(settings)

    eval_path = Path(__file__).resolve().parents[1] / "fixtures" / "d01_eval_set.jsonl"
    first_case = json.loads(eval_path.read_text(encoding="utf-8").splitlines()[0])

    res = parse_and_validate(
        provider,
        system=(
            "You are IntelliLearn's Study Partner. Answer using ONLY <context>. "
            "Cite labels like S1 in used_sources."
        ),
        messages=[
            ChatMessage(
                role="user",
                content=(
                    '<context><source label="S1" material="OS_notes" pages="1-1">'
                    "An Operating System (OS) is system software that acts as an intermediary "
                    "between the computer user/application programs and the computer hardware."
                    "</source></context>"
                    f"<question>{first_case['question']}</question>"
                ),
            )
        ],
        model_cls=QAOutput,
        json_schema=QAOutput.model_json_schema(),
        validators=[lambda out: validate_qa_output(out, valid_labels={"S1"})],
        temperature=0.2,
        max_output_tokens=400,
        timeout_s=30.0,
    )
    assert res.data.grounded is True
    assert "S1" in res.data.used_sources
