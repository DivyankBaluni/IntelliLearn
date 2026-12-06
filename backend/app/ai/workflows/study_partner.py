"""StudyPartnerWorkflow: retrieve -> guard -> prompt -> LLM -> validate (docs/05 §5.3-5.4, §7)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session

from app.ai.llm.base import ChatMessage, LLMProvider
from app.ai.llm.structured import parse_and_validate
from app.ai.prompts.loader import escape_xml_data, render_prompt
from app.ai.validators.answer_validator import (
    QAOutput,
    is_comparison_question,
    validate_comparison_table,
    validate_qa_output,
)
from app.core.config import Settings
from app.core.enums import MessageMode
from app.core.logging import get_logger
from app.rag.retriever import CourseRetriever, RetrievedChunk

logger = get_logger(__name__)

_NOT_COVERED_TEMPLATE = (
    "I couldn't find this in the selected materials. "
    "Try rephrasing your question, broadening the topic/material scope, "
    "or enabling general knowledge."
)


@dataclass(frozen=True)
class StudyPartnerInput:
    """Inputs for a single Study Partner turn."""

    course_id: uuid.UUID
    query: str
    mode: MessageMode = MessageMode.QA
    topic_id: uuid.UUID | None = None
    material_ids: list[uuid.UUID] | None = None
    allow_general_knowledge: bool = False
    history_turns: list[tuple[str, str]] | None = None


@dataclass(frozen=True)
class StudyPartnerResult:
    """Validated Study Partner output ready for deterministic DB persistence."""

    answer: str
    grounded: bool
    sources: list[RetrievedChunk]
    cited_labels: set[str]
    prompt_version: str
    llm_provider: str | None
    llm_model: str | None
    latency_ms: int
    input_tokens: int | None
    output_tokens: int | None
    metadata: dict[str, Any]


def _format_context(chunks: list[RetrievedChunk]) -> str:
    blocks: list[str] = []
    for ch in chunks:
        mat_title = escape_xml_data(ch.material_title).replace('"', "&quot;")
        body = escape_xml_data(ch.content)
        blocks.append(
            f'<source label="{ch.label}" material="{mat_title}" '
            f'pages="{ch.page_start}-{ch.page_end}">{body}</source>'
        )
    return "\n".join(blocks)


def _format_history(turns: list[tuple[str, str]] | None, max_turns: int) -> str:
    if not turns or max_turns <= 0:
        return "(none)"
    trimmed = turns[-max_turns:]
    lines = [f"{role}: {escape_xml_data(content)}" for role, content in trimmed]
    return "\n".join(lines)


class StudyPartnerWorkflow:
    """Plain Python workflow orchestrating retrieval, prompting, and answer validation."""

    def __init__(
        self,
        *,
        provider: LLMProvider,
        retriever: CourseRetriever,
        settings: Settings,
    ) -> None:
        self._provider = provider
        self._retriever = retriever
        self._settings = settings

    def run(self, db: Session, req: StudyPartnerInput) -> StudyPartnerResult:
        retrieval = self._retriever.retrieve(
            db,
            course_id=req.course_id,
            query=req.query,
            topic_id=req.topic_id,
            material_ids=req.material_ids,
        )

        # Not-covered guard: 0 LLM calls when retrieval is empty and general knowledge disabled
        if not retrieval.chunks and not req.allow_general_knowledge:
            return StudyPartnerResult(
                answer=_NOT_COVERED_TEMPLATE,
                grounded=False,
                sources=[],
                cited_labels=set(),
                prompt_version="none",
                llm_provider=None,
                llm_model=None,
                latency_ms=0,
                input_tokens=None,
                output_tokens=None,
                metadata={
                    "max_score": retrieval.max_score,
                    "scope": retrieval.scope,
                    "not_covered": True,
                },
            )

        history_str = _format_history(req.history_turns, self._settings.chat_history_turns)
        question_str = escape_xml_data(req.query)

        is_comparison = is_comparison_question(req.query)

        if not retrieval.chunks and req.allow_general_knowledge:
            prompt_version, system_prompt, user_prompt = render_prompt(
                "qa_general_v2",
                history=history_str,
                question=question_str,
            )
            valid_labels: set[str] = set()
            validators = [lambda out: validate_qa_output(out, valid_labels=valid_labels)]
            if is_comparison:
                validators.append(
                    lambda out: validate_comparison_table(out, require_if_grounded=False)
                )
        else:
            prompt_name = "explain_v2" if req.mode == MessageMode.EXPLAIN else "qa_v2"
            prompt_version, system_prompt, user_prompt = render_prompt(
                prompt_name,
                context=_format_context(retrieval.chunks),
                history=history_str,
                question=question_str,
            )
            valid_labels = {ch.label for ch in retrieval.chunks}
            validators = [lambda out: validate_qa_output(out, valid_labels=valid_labels)]
            if is_comparison:
                validators.append(
                    lambda out: validate_comparison_table(out, require_if_grounded=True)
                )

        validated = parse_and_validate(
            self._provider,
            system=system_prompt,
            messages=[ChatMessage(role="user", content=user_prompt)],
            model_cls=QAOutput,
            json_schema=QAOutput.model_json_schema(),
            validators=validators,
            temperature=self._settings.llm_temperature_qa,
            max_output_tokens=self._settings.llm_max_output_tokens,
            timeout_s=float(self._settings.llm_timeout_seconds),
            max_repairs=1,
        )

        # If materials were retrieved but did not cover the question and general knowledge is
        # enabled, run the general-knowledge prompt so the answer is explicitly ungrounded.
        used_general_fallback = False
        if retrieval.chunks and not validated.data.grounded and req.allow_general_knowledge:
            prompt_version, gk_system, gk_user = render_prompt(
                "qa_general_v2",
                history=history_str,
                question=question_str,
            )
            gk_validators = [lambda out: validate_qa_output(out, valid_labels=set())]
            if is_comparison:
                gk_validators.append(
                    lambda out: validate_comparison_table(out, require_if_grounded=False)
                )
            validated = parse_and_validate(
                self._provider,
                system=gk_system,
                messages=[ChatMessage(role="user", content=gk_user)],
                model_cls=QAOutput,
                json_schema=QAOutput.model_json_schema(),
                validators=gk_validators,
                temperature=self._settings.llm_temperature_qa,
                max_output_tokens=self._settings.llm_max_output_tokens,
                timeout_s=float(self._settings.llm_timeout_seconds),
                max_repairs=1,
            )
            used_general_fallback = True

        # Enforce ungrounded state if general knowledge fallback was used without sources
        final_grounded = (
            validated.data.grounded if (retrieval.chunks and not used_general_fallback) else False
        )
        cited_labels = (
            set(validated.data.used_sources)
            if (retrieval.chunks and not used_general_fallback)
            else set()
        )

        logger.info(
            "llm_workflow_completed",
            workflow="StudyPartnerWorkflow",
            provider=validated.result.provider,
            model=validated.result.model,
            prompt_version=prompt_version,
            input_tokens=validated.result.input_tokens,
            output_tokens=validated.result.output_tokens,
            latency_ms=validated.result.latency_ms,
            repairs_used=validated.repairs_used,
            outcome="ok",
        )

        return StudyPartnerResult(
            answer=validated.data.answer,
            grounded=final_grounded,
            sources=retrieval.chunks,
            cited_labels=cited_labels,
            prompt_version=prompt_version,
            llm_provider=validated.result.provider,
            llm_model=validated.result.model,
            latency_ms=validated.result.latency_ms,
            input_tokens=validated.result.input_tokens,
            output_tokens=validated.result.output_tokens,
            metadata={
                "max_score": retrieval.max_score,
                "scope": retrieval.scope,
                "scores": [round(ch.score, 4) for ch in retrieval.chunks],
                "allow_general_knowledge": req.allow_general_knowledge,
            },
        )
