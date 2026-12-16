"""Practice evaluation with Gemini: does this attempt use the target pattern?

The model reports observations only; app/coaching/evaluation.py turns them into
an outcome with deterministic rules.
"""

from __future__ import annotations

from typing import Any, Literal, Protocol

from pydantic import BaseModel, Field

from app.prompts import EVALUATION_PROMPT_VERSION, EVALUATION_SYSTEM_INSTRUCTION, evaluation_input
from app.schemas import Lesson
from app.services.gemini import GeminiClient, gemini_schema
from app.services.language_analysis import Clarity, Phrase, RawText


class RawEvaluation(BaseModel):
    target_used: Literal["yes", "partly", "no", "cannot_tell"]
    evidence_phrase: Phrase | None = Field(description="Exact quote from the attempt.")
    answers_question: bool
    uses_hindi_for_target: bool
    transcript_clarity: Clarity
    feedback: RawText


EVALUATION_SCHEMA = gemini_schema(RawEvaluation)


class EvaluationProvider(Protocol):
    @property
    def model(self) -> str: ...

    async def evaluate(self, *, lesson: Lesson, attempt: str) -> Any: ...


class GeminiPracticeEvaluator:
    prompt_version = EVALUATION_PROMPT_VERSION

    def __init__(self, gemini: GeminiClient) -> None:
        self._gemini = gemini

    @property
    def model(self) -> str:
        return self._gemini.model

    async def evaluate(self, *, lesson: Lesson, attempt: str) -> Any:
        improvement = lesson.improvement
        return await self._gemini.generate_json(
            system_instruction=EVALUATION_SYSTEM_INSTRUCTION,
            user_input=evaluation_input(
                skill_id=improvement.skill_id,
                pattern=improvement.reusable_pattern,
                model_expression=improvement.improved_expression,
                alternatives=improvement.alternative_expressions,
                original_phrase=improvement.source_phrase,
                exercise_kind=lesson.exercise.kind,
                exercise_question=lesson.exercise.question,
                attempt=attempt,
            ),
            schema=EVALUATION_SCHEMA,
            what="Checking your answer",
        )
