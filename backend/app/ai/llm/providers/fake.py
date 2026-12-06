"""Deterministic, scriptable FakeLLMProvider for development and tests (docs/05 §2.2)."""

import json
from collections import deque
from collections.abc import Callable, Iterable
from typing import Any

from app.ai.llm.base import ChatMessage, LLMError, LLMResult

ScriptedItem = (
    str | dict[str, Any] | Exception | Callable[[list[ChatMessage]], str | dict[str, Any]]
)


class FakeLLMProvider:
    """Test double implementing LLMProvider with deterministic scriptable responses."""

    def __init__(self, model: str = "fake-llm-v1") -> None:
        self.name = "fake"
        self.model = model
        self._queue: deque[ScriptedItem] = deque()
        self.calls: list[dict[str, Any]] = []

    def script(self, items: Iterable[ScriptedItem]) -> None:
        """Queue canned responses, dicts, callables, or exceptions for upcoming calls."""
        self._queue.extend(items)

    def reset(self) -> None:
        """Clear queued scripts and recorded call history."""
        self._queue.clear()
        self.calls.clear()

    def _next_item(
        self,
        *,
        kind: str,
        system: str,
        messages: list[ChatMessage],
        temperature: float,
        max_output_tokens: int,
        timeout_s: float,
        json_schema: dict[str, Any] | None = None,
    ) -> tuple[str, dict[str, Any] | None]:
        self.calls.append(
            {
                "kind": kind,
                "system": system,
                "messages": list(messages),
                "temperature": temperature,
                "max_output_tokens": max_output_tokens,
                "timeout_s": timeout_s,
            }
        )

        if self._queue:
            item = self._queue.popleft()
            if isinstance(item, Exception):
                raise item
            if callable(item):
                item = item(messages)
            if isinstance(item, dict):
                return json.dumps(item), item
            try:
                parsed = json.loads(item)
                return item, parsed if isinstance(parsed, dict) else None
            except json.JSONDecodeError:
                return item, None

        if kind == "structured":
            props = (json_schema or {}).get("properties", {})
            if isinstance(props, dict) and "questions" in props:
                quiz_obj: dict[str, Any] = {
                    "questions": [
                        {
                            "question_text": (
                                f"Deterministic sample question {idx} from the course excerpt?"
                            ),
                            "options": [
                                f"Correct concept {idx}",
                                f"Distractor A for {idx}",
                                f"Distractor B for {idx}",
                                f"Distractor C for {idx}",
                            ],
                            "correct_index": 0,
                            "explanation": f"Derived from [S1] for question {idx}.",
                            "difficulty": "medium",
                            "source_labels": ["S1"],
                        }
                        for idx in range(1, 6)
                    ]
                }
                return json.dumps(quiz_obj), quiz_obj
            default_obj: dict[str, Any] = {
                "answer": "Deterministic fake response.",
                "grounded": False,
                "used_sources": [],
            }
            return json.dumps(default_obj), default_obj

        return "Deterministic fake response.", None

    def generate_text(
        self,
        *,
        system: str,
        messages: list[ChatMessage],
        temperature: float,
        max_output_tokens: int,
        timeout_s: float,
    ) -> LLMResult:
        """Return a deterministic text LLMResult."""
        text, _ = self._next_item(
            kind="text",
            system=system,
            messages=messages,
            temperature=temperature,
            max_output_tokens=max_output_tokens,
            timeout_s=timeout_s,
        )
        return LLMResult(
            text=text,
            parsed=None,
            input_tokens=sum(len(m.content.split()) for m in messages),
            output_tokens=len(text.split()),
            latency_ms=1,
            provider=self.name,
            model=self.model,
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
        """Return a deterministic structured LLMResult."""
        if timeout_s <= 0:
            raise LLMError("timeout_s must be positive.")
        text, parsed = self._next_item(
            kind="structured",
            system=system,
            messages=messages,
            temperature=temperature,
            max_output_tokens=max_output_tokens,
            timeout_s=timeout_s,
            json_schema=json_schema,
        )
        return LLMResult(
            text=text,
            parsed=parsed,
            input_tokens=sum(len(m.content.split()) for m in messages),
            output_tokens=len(text.split()),
            latency_ms=1,
            provider=self.name,
            model=self.model,
        )
