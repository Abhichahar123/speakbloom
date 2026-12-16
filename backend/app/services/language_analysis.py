"""Language analysis with Gemini: what the learner said and what could be taught.

The model only *proposes*. Output is validated per item (see
app/coaching/validation.py) so one malformed suggestion is dropped instead of
failing the whole answer, and the coaching engine decides what to teach.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.prompts import ANALYSIS_PROMPT_VERSION, ANALYSIS_SYSTEM_INSTRUCTION, analysis_input
from app.schemas import ImprovementCategory, MeaningImpact, SkillId
from app.services.gemini import GeminiClient, gemini_schema

Clarity = Literal["clear", "partly_unclear", "unclear"]

Phrase = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
Sentence = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=600)]


class RawText(BaseModel):
    """Learner-facing text in each explanation language."""

    en: Sentence = Field(description="Simple English.")
    hi: Sentence = Field(description="Hindi in Devanagari script.")
    hinglish: Sentence = Field(description="Roman-script Hindi mixed with English.")


class RawSuccess(BaseModel):
    source_phrase: Phrase = Field(description="Exact quote from the transcript.")
    message: RawText = Field(description="What the learner communicated, said to them.")


class RawImprovement(BaseModel):
    source_phrase: Phrase = Field(description="Exact quote from the transcript, same script.")
    category: ImprovementCategory
    meaning_impact: MeaningImpact
    skill_id: SkillId
    improved_expression: Phrase = Field(description="Complete improved English sentence.")
    alternative_expressions: list[Phrase] = Field(max_length=3)
    reusable_pattern: Phrase = Field(description="Frame with ____ for the changeable part.")
    pattern_chunks: list[Phrase] = Field(min_length=1, max_length=4)
    explanation: RawText
    hint: RawText = Field(description="A clue that does not reveal the full answer.")
    hint_frame: Phrase | None = Field(description="Improved sentence with key words as ___.")
    new_context_question: Phrase
    new_context_example: Phrase


class AnalysisOutput(BaseModel):
    """The JSON shape requested from the model."""

    transcript_clarity: Clarity
    clarification_request: RawText | None
    intent_summary: Sentence
    communication_successes: list[RawSuccess] = Field(max_length=4)
    improvements: list[RawImprovement] = Field(max_length=6)


class AnalysisEnvelope(BaseModel):
    """Lenient top level: items are validated one by one afterwards."""

    model_config = ConfigDict(extra="ignore")

    transcript_clarity: Clarity
    clarification_request: Any = None
    intent_summary: Any = None
    communication_successes: list[Any] = Field(default_factory=list)
    improvements: list[Any] = Field(default_factory=list)


ANALYSIS_SCHEMA = gemini_schema(AnalysisOutput)


class AnalysisProvider(Protocol):
    @property
    def model(self) -> str: ...

    async def analyze(self, *, question: str, transcript: str) -> Any: ...


class GeminiLanguageAnalyzer:
    prompt_version = ANALYSIS_PROMPT_VERSION

    def __init__(self, gemini: GeminiClient) -> None:
        self._gemini = gemini

    @property
    def model(self) -> str:
        return self._gemini.model

    async def analyze(self, *, question: str, transcript: str) -> Any:
        return await self._gemini.generate_json(
            system_instruction=ANALYSIS_SYSTEM_INSTRUCTION,
            user_input=analysis_input(question, transcript),
            schema=ANALYSIS_SCHEMA,
            what="Feedback",
        )
