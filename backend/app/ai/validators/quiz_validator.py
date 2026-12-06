"""Quiz question validation and position-bias option shuffling (docs/05 §6)."""

from __future__ import annotations

import random

from pydantic import BaseModel, Field

from app.core.enums import QuestionDifficulty


class QuizQuestionItem(BaseModel):
    """Single LLM-generated multiple-choice question before persistence."""

    question_text: str = Field(min_length=1, max_length=2000)
    options: list[str] = Field(min_length=4, max_length=4)
    correct_index: int = Field(ge=0, le=3)
    explanation: str = Field(min_length=1, max_length=2000)
    difficulty: QuestionDifficulty = QuestionDifficulty.MEDIUM
    source_labels: list[str] = Field(min_length=1)


class QuizGenerationOutput(BaseModel):
    """Structured LLM output for quiz_generate_v1."""

    questions: list[QuizQuestionItem] = Field(min_length=1)


def validate_quiz_question(
    item: QuizQuestionItem,
    *,
    valid_labels: set[str],
) -> QuizQuestionItem | None:
    """Validate one question item; return cleaned item or None if invalid."""
    stem = item.question_text.strip()
    explanation = item.explanation.strip()
    if len(stem) < 8 or not explanation:
        return None

    cleaned_options = [opt.strip() for opt in item.options]
    if len(cleaned_options) != 4 or any(not opt for opt in cleaned_options):
        return None
    if len({opt.lower() for opt in cleaned_options}) != 4:
        return None

    if not (0 <= item.correct_index <= 3):
        return None

    filtered_labels = [
        lbl for lbl in dict.fromkeys(s.strip() for s in item.source_labels) if lbl in valid_labels
    ]
    if not filtered_labels:
        return None

    return QuizQuestionItem(
        question_text=stem,
        options=cleaned_options,
        correct_index=item.correct_index,
        explanation=explanation,
        difficulty=item.difficulty,
        source_labels=filtered_labels,
    )


def shuffle_question_options(
    item: QuizQuestionItem,
    rng: random.Random,
) -> QuizQuestionItem:
    """Deterministically shuffle the 4 options and remap correct_index (docs/05 §6)."""
    indices = [0, 1, 2, 3]
    rng.shuffle(indices)
    shuffled_options = [item.options[idx] for idx in indices]
    new_correct = indices.index(item.correct_index)
    return item.model_copy(update={"options": shuffled_options, "correct_index": new_correct})
