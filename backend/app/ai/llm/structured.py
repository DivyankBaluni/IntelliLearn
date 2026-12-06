"""Structured LLM output parsing, Pydantic validation, and bounded repair (docs/05 §4)."""

import json
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ValidationError

from app.ai.llm.base import ChatMessage, LLMInvalidOutput, LLMProvider, LLMResult


@dataclass(frozen=True)
class ValidatedLLMOutput[TModel: BaseModel]:
    """Validated structured output paired with the final LLMResult metadata."""

    data: TModel
    result: LLMResult
    repairs_used: int


def parse_and_validate[TModel: BaseModel](
    provider: LLMProvider,
    *,
    system: str,
    messages: list[ChatMessage],
    model_cls: type[TModel],
    json_schema: dict[str, Any],
    validators: Iterable[Callable[[TModel], TModel]] = (),
    temperature: float = 0.2,
    max_output_tokens: int = 1500,
    timeout_s: float = 60.0,
    max_repairs: int = 1,
) -> ValidatedLLMOutput[TModel]:
    """Call generate_structured, validate JSON + schema + domain rules, with bounded repair."""
    validator_list = list(validators)
    attempt_messages = list(messages)
    last_error = "Invalid structured output."

    for attempt in range(max_repairs + 1):
        result = provider.generate_structured(
            system=system,
            messages=attempt_messages,
            json_schema=json_schema,
            temperature=temperature,
            max_output_tokens=max_output_tokens,
            timeout_s=timeout_s,
        )
        try:
            payload: Any = result.parsed if result.parsed is not None else json.loads(result.text)
            if not isinstance(payload, dict):
                raise ValueError("LLM structured response must be a JSON object.")
            validated = model_cls.model_validate(payload)
            for fn in validator_list:
                validated = fn(validated)
            return ValidatedLLMOutput(data=validated, result=result, repairs_used=attempt)
        except (json.JSONDecodeError, ValidationError, ValueError) as exc:
            last_error = str(exc)
            if attempt >= max_repairs:
                break
            attempt_messages = [
                *messages,
                ChatMessage(role="assistant", content=result.text[:1000]),
                ChatMessage(
                    role="user",
                    content=(
                        "Your previous JSON response failed validation with error: "
                        f"{last_error}. Return ONLY valid JSON matching the schema."
                    ),
                ),
            ]

    raise LLMInvalidOutput(
        "LLM output failed structured validation.",
        reason=last_error[:300],
    )
