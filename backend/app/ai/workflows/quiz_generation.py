"""QuizGenerationWorkflow: sample -> generate -> validate -> shuffle -> persist (docs/05 §6)."""

from __future__ import annotations

import random
import re
import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.llm.base import (
    ChatMessage,
    LLMAuthenticationError,
    LLMError,
    LLMInvalidOutput,
    LLMProvider,
)
from app.ai.llm.structured import parse_and_validate
from app.ai.prompts.loader import escape_xml_data, render_prompt
from app.ai.validators.quiz_validator import (
    QuizGenerationOutput,
    QuizQuestionItem,
    shuffle_question_options,
    validate_quiz_question,
)
from app.core.config import Settings
from app.core.enums import MaterialStatus, QuestionDifficulty, QuizDifficulty, QuizErrorCode
from app.core.logging import get_logger
from app.modules.materials.models import DocumentChunk, Material
from app.modules.topics.models import Topic

logger = get_logger(__name__)

_MAX_CHUNKS_PER_CALL = 8
_BATCH_SIZE = 5
_MAX_REGEN_ROUNDS = 2
_STEM_NORM_RE = re.compile(r"[^a-z0-9]+")
_WORD_RE = re.compile(r"[a-z0-9]{3,}")
_STOPWORDS = frozenset(
    {
        "the",
        "and",
        "for",
        "that",
        "this",
        "with",
        "from",
        "are",
        "was",
        "were",
        "have",
        "has",
        "had",
        "not",
        "but",
        "can",
        "will",
        "which",
        "what",
        "when",
        "where",
        "who",
        "why",
        "how",
        "into",
        "their",
        "they",
        "them",
        "then",
        "than",
        "also",
        "only",
        "such",
        "each",
        "more",
        "most",
        "about",
        "between",
        "within",
        "using",
        "used",
    }
)


class QuizGenerationError(Exception):
    """Domain failure during quiz generation mapped to QuizErrorCode."""

    def __init__(self, code: QuizErrorCode, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class QuizGenerationInput:
    """Inputs for QuizGenerationWorkflow."""

    course_id: uuid.UUID
    requested_count: int
    difficulty: QuizDifficulty = QuizDifficulty.MIXED
    topic_id: uuid.UUID | None = None
    material_ids: list[uuid.UUID] | None = None
    seed: int | None = None
    allow_general_knowledge: bool = False


@dataclass(frozen=True)
class PreparedQuizQuestion:
    """Validated, shuffled question ready for persistence."""

    position: int
    topic_id: uuid.UUID
    question_text: str
    options: list[str]
    correct_index: int
    explanation: str
    difficulty: QuestionDifficulty
    source_chunk_ids: list[uuid.UUID]


@dataclass(frozen=True)
class QuizGenerationResult:
    """Output of QuizGenerationWorkflow ready for atomic DB persistence."""

    questions: list[PreparedQuizQuestion]
    llm_provider: str
    llm_model: str
    prompt_version: str
    seed: int
    difficulty_mix: dict[str, int]


def compute_difficulty_mix(count: int, difficulty: QuizDifficulty) -> dict[str, int]:
    """Compute requested question counts per difficulty (40/40/20 for mixed)."""
    if difficulty != QuizDifficulty.MIXED:
        return {difficulty.value: count}
    easy = round(count * 0.4)
    medium = round(count * 0.4)
    hard = max(0, count - easy - medium)
    if easy + medium + hard < count:
        medium += count - (easy + medium + hard)
    return {"easy": easy, "medium": medium, "hard": hard}


def _normalize_stem(text: str) -> str:
    return _STEM_NORM_RE.sub(" ", text.lower()).strip()


def _content_tokens(text: str) -> set[str]:
    return {w for w in _WORD_RE.findall(text.lower()) if w not in _STOPWORDS}


def _is_grounded_in_chunks(
    item: QuizQuestionItem,
    label_map: dict[str, tuple[DocumentChunk, Material]],
    *,
    strict: bool = True,
) -> bool:
    """Verify the question + correct option share non-trivial terms with cited chunks."""
    cited_text = " ".join(
        label_map[lbl][0].content for lbl in item.source_labels if lbl in label_map
    )
    chunk_tokens = _content_tokens(cited_text)
    if not chunk_tokens:
        return False
    claim_text = f"{item.question_text} {item.options[item.correct_index]}"
    claim_tokens = _content_tokens(claim_text)
    overlap = len(chunk_tokens & claim_tokens)
    if strict and len(claim_tokens) >= 4:
        return overlap >= 2
    return overlap >= 1


def _sample_stratified_chunks(
    rows: list[tuple[DocumentChunk, Material]],
    *,
    target_count: int,
    rng: random.Random,
) -> list[tuple[DocumentChunk, Material]]:
    """Sample up to target_count diverse chunks stratified by (topic_id, material_id)."""
    buckets: dict[tuple[uuid.UUID, uuid.UUID], list[tuple[DocumentChunk, Material]]] = {}
    for chunk, mat in rows:
        effective_tid = chunk.topic_id or mat.topic_id
        buckets.setdefault((effective_tid, mat.id), []).append((chunk, mat))

    keys = sorted(buckets.keys(), key=lambda k: (str(k[0]), str(k[1])))
    for key in keys:
        rng.shuffle(buckets[key])

    sampled: list[tuple[DocumentChunk, Material]] = []
    while len(sampled) < target_count:
        progressed = False
        for key in keys:
            if buckets[key]:
                sampled.append(buckets[key].pop(0))
                progressed = True
                if len(sampled) >= target_count:
                    break
        if not progressed:
            break
    return sampled


class QuizGenerationWorkflow:
    """Generates, validates, and shuffles grounded MCQs from ready course chunks."""

    def __init__(
        self,
        *,
        provider: LLMProvider,
        settings: Settings,
    ) -> None:
        self._provider = provider
        self._settings = settings

    def run(self, db: Session, params: QuizGenerationInput) -> QuizGenerationResult:
        """Execute quiz generation without mutating DB state."""
        seed = (
            params.seed if params.seed is not None else random.SystemRandom().randint(1, 2**31 - 1)
        )
        rng = random.Random(seed)  # noqa: S311 - deterministic shuffle, non-cryptographic

        stmt = (
            select(DocumentChunk, Material)
            .join(Material, Material.id == DocumentChunk.material_id)
            .where(
                DocumentChunk.course_id == params.course_id,
                Material.course_id == params.course_id,
                Material.status == MaterialStatus.READY.value,
            )
            .order_by(Material.created_at.asc(), DocumentChunk.chunk_index.asc())
        )
        if params.topic_id is not None:
            topic_row = db.get(Topic, params.topic_id)
            source_mids: list[uuid.UUID] = []
            if topic_row is not None and topic_row.course_id == params.course_id:
                for entry in topic_row.source_pages or []:
                    raw_mid = entry.get("material_id")
                    if raw_mid:
                        try:
                            source_mids.append(uuid.UUID(str(raw_mid)))
                        except ValueError:
                            continue
            cond = (DocumentChunk.topic_id == params.topic_id) | (
                DocumentChunk.topic_id.is_(None) & (Material.topic_id == params.topic_id)
            )
            if source_mids:
                cond = cond | Material.id.in_(source_mids)
            stmt = stmt.where(cond)
        if params.material_ids:
            stmt = stmt.where(Material.id.in_(params.material_ids))

        rows = [(row[0], row[1]) for row in db.execute(stmt).all()]
        if not rows:
            raise QuizGenerationError(
                QuizErrorCode.NO_READY_MATERIAL,
                "No ready materials found in the selected scope.",
            )

        total_words = sum(max(0, int(chunk.word_count or 0)) for chunk, _ in rows)
        if self._provider.name != "fake" and total_words < max(15, params.requested_count * 8):
            raise QuizGenerationError(
                QuizErrorCode.INSUFFICIENT_VALID_QUESTIONS,
                "Selected materials do not contain enough content to generate "
                f"{params.requested_count} grounded questions. Add more notes or lower the count.",
            )

        sample_target = min(len(rows), max(params.requested_count * 2, 4))
        pool = _sample_stratified_chunks(rows, target_count=sample_target, rng=rng)
        difficulty_mix = compute_difficulty_mix(params.requested_count, params.difficulty)

        accepted: list[tuple[QuizQuestionItem, dict[str, tuple[DocumentChunk, Material]]]] = []
        seen_stems: set[str] = set()

        rounds = 0
        max_total_calls = (
            (params.requested_count + _BATCH_SIZE - 1) // _BATCH_SIZE
        ) + _MAX_REGEN_ROUNDS
        while len(accepted) < params.requested_count and rounds < max_total_calls:
            needed = min(_BATCH_SIZE, params.requested_count - len(accepted))
            batch_chunks = self._pick_batch_chunks(pool, round_idx=rounds, rng=rng)
            label_map = {f"S{idx + 1}": pair for idx, pair in enumerate(batch_chunks)}
            context_block = "\n\n".join(
                f"[{label}] (material={escape_xml_data(mat.title)}, "
                f"p.{chunk.page_start}-{chunk.page_end})\n"
                f"{escape_xml_data(chunk.content)}"
                for label, (chunk, mat) in label_map.items()
            )
            grounding_rule = (
                "COVERAGE-GAP FALLBACK ENABLED: Derive questions primarily from <context>. "
                "Only when <context> lacks enough distinct facts for the requested count, you "
                "may supplement with closely related foundational concepts from the same topic, "
                "while still citing the nearest [S#] label and noting in the explanation what "
                "extends beyond the excerpt. Never generate unrelated trivia."
                if params.allow_general_knowledge
                else "STRICT SOURCE-ONLY: Every question, correct answer, distractor, and "
                "explanation MUST be derived ONLY from facts explicitly stated in <context>. "
                "Do NOT use outside knowledge or unstated assumptions. If <context> does not "
                "support the full count, output ONLY as many grounded questions as <context> "
                "directly supports."
            )
            difficulty_rule = (
                f"Generate a balanced mix matching {difficulty_mix} across easy, medium, and hard."
                if params.difficulty == QuizDifficulty.MIXED
                else f"Every question MUST have difficulty='{params.difficulty.value}'."
            )
            prompt_version, system_prompt, user_prompt = render_prompt(
                "quiz_generate_v1",
                context=context_block,
                count=str(needed),
                difficulty=params.difficulty.value,
                grounding_rule=grounding_rule,
                difficulty_rule=difficulty_rule,
            )

            try:
                validated = parse_and_validate(
                    self._provider,
                    system=system_prompt,
                    messages=[ChatMessage(role="user", content=user_prompt)],
                    model_cls=QuizGenerationOutput,
                    json_schema=QuizGenerationOutput.model_json_schema(),
                    temperature=0.3,
                    max_output_tokens=2000,
                    timeout_s=float(self._settings.llm_timeout_seconds),
                    max_repairs=1,
                )
            except LLMAuthenticationError:
                raise
            except LLMInvalidOutput as exc:
                logger.warning("quiz_generation_invalid_batch", round=rounds, reason=str(exc))
                rounds += 1
                continue
            except LLMError as exc:
                raise QuizGenerationError(
                    QuizErrorCode.LLM_UNAVAILABLE,
                    "LLM provider failed during quiz generation.",
                ) from exc

            valid_labels = set(label_map.keys())
            for raw_item in validated.data.questions:
                checked = validate_quiz_question(raw_item, valid_labels=valid_labels)
                if checked is None:
                    continue
                if (
                    params.difficulty != QuizDifficulty.MIXED
                    and checked.difficulty.value != params.difficulty.value
                    and rounds < max_total_calls - 1
                ):
                    logger.warning(
                        "quiz_question_rejected_difficulty_mismatch",
                        round=rounds,
                        expected=params.difficulty.value,
                        actual=checked.difficulty.value,
                    )
                    continue
                if self._provider.name != "fake" and not _is_grounded_in_chunks(
                    checked,
                    label_map,
                    strict=not params.allow_general_knowledge,
                ):
                    logger.warning(
                        "quiz_question_rejected_ungrounded",
                        round=rounds,
                        stem=checked.question_text[:80],
                    )
                    continue
                norm = _normalize_stem(checked.question_text)
                if norm in seen_stems:
                    continue
                seen_stems.add(norm)
                accepted.append((checked, label_map))
                if len(accepted) >= params.requested_count:
                    break

            rounds += 1

        if len(accepted) < params.requested_count:
            raise QuizGenerationError(
                QuizErrorCode.INSUFFICIENT_VALID_QUESTIONS,
                f"Generated {len(accepted)} valid questions out of {params.requested_count}.",
            )

        prepared: list[PreparedQuizQuestion] = []
        for idx, (item, label_map) in enumerate(accepted[: params.requested_count], start=1):
            shuffled = shuffle_question_options(item, rng)
            chunk_ids = [label_map[lbl][0].id for lbl in shuffled.source_labels]
            first_chunk, first_material = label_map[shuffled.source_labels[0]]
            q_topic_id = params.topic_id or first_chunk.topic_id or first_material.topic_id
            prepared.append(
                PreparedQuizQuestion(
                    position=idx,
                    topic_id=q_topic_id,
                    question_text=shuffled.question_text,
                    options=shuffled.options,
                    correct_index=shuffled.correct_index,
                    explanation=shuffled.explanation,
                    difficulty=shuffled.difficulty,
                    source_chunk_ids=chunk_ids,
                )
            )

        return QuizGenerationResult(
            questions=prepared,
            llm_provider=self._provider.name,
            llm_model=self._provider.model,
            prompt_version="quiz_generate_v1",
            seed=seed,
            difficulty_mix=difficulty_mix,
        )

    @staticmethod
    def _pick_batch_chunks(
        pool: list[tuple[DocumentChunk, Material]],
        *,
        round_idx: int,
        rng: random.Random,
    ) -> list[tuple[DocumentChunk, Material]]:
        if len(pool) <= _MAX_CHUNKS_PER_CALL:
            return list(pool)
        start = (round_idx * _MAX_CHUNKS_PER_CALL) % len(pool)
        rotated = pool[start:] + pool[:start]
        picked = rotated[:_MAX_CHUNKS_PER_CALL]
        rng.shuffle(picked)
        return picked
