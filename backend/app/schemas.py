"""API contract: request and response models for every endpoint.

`frontend/src/types/api.ts` mirrors these definitions; keep them in step.
Length limits live here (not in the LLM JSON schema) because Gemini ignores
``minLength``/``maxLength`` during constrained decoding.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

# ---------------------------------------------------------------------------
# Shared vocabulary
# ---------------------------------------------------------------------------

FeedbackDepth = Literal["gentle", "detailed"]
"""UI labels: "One step at a time" (gentle) and "Challenge me" (detailed)."""

ExplanationLanguage = Literal["en", "hi", "hinglish"]
ImprovementCategory = Literal["grammar", "natural_expression", "language_bridge"]
MeaningImpact = Literal["blocks_meaning", "noticeable", "minor"]
AssistanceLevel = Literal["guided", "hint", "independent"]
PracticeOutcome = Literal["success", "needs_help", "uncertain"]
Demonstrated = Literal[
    "guided_repetition",
    "assisted_recall",
    "independent_application",
    "not_yet",
    "unclear",
]
ProgressLabel = Literal[
    "practicing",
    "completed_with_help",
    "used_independently",
    "needs_another_attempt",
]
LearnerRequest = Literal["hint", "easier", "another_example", "challenge"]
ResultSource = Literal["live", "demo_fixture"]

SkillId = Literal[
    "self_introduction",
    "describing_location",
    "expressing_preferences",
    "talking_about_interests",
    "educational_background",
    "describing_work",
    "describing_family",
    "simple_present",
    "simple_past",
    "present_perfect",
    "future_goals",
    "connecting_ideas",
]

ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
MediumText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=600)]
TranscriptText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)
]
FixtureId = Annotated[str, StringConstraints(pattern=r"^[a-z0-9_.-]{1,64}$")]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LocalizedText(StrictModel):
    """The same message in each explanation language, so switching is instant."""

    en: MediumText
    hi: MediumText
    hinglish: MediumText


class Span(StrictModel):
    """Code-point offsets into the transcript the phrase was found in."""

    start: int = Field(ge=0)
    end: int = Field(ge=0)


class Preferences(StrictModel):
    feedback_depth: FeedbackDepth
    explanation_language: ExplanationLanguage


class SkillState(StrictModel):
    """One skill's learning history. Stored in the browser, computed by the engine."""

    skill_id: SkillId
    level: AssistanceLevel
    guided_successes: int = Field(default=0, ge=0, le=10_000)
    independent_successes: int = Field(default=0, ge=0, le=10_000)
    recent_outcomes: list[PracticeOutcome] = Field(default_factory=list, max_length=5)
    needs_review: bool = False
    label: ProgressLabel = "practicing"
    updated_at: str | None = Field(default=None, max_length=40)


# ---------------------------------------------------------------------------
# Lesson content
# ---------------------------------------------------------------------------


class Success(StrictModel):
    """Something the learner communicated, tied to their own words."""

    source_phrase: ShortText
    span: Span
    message: LocalizedText


class Improvement(StrictModel):
    """One evidence-grounded teaching point, with materials for every level."""

    id: Annotated[str, StringConstraints(pattern=r"^imp-[0-9]{1,2}$")]
    source_phrase: ShortText
    span: Span
    category: ImprovementCategory
    meaning_impact: MeaningImpact
    skill_id: SkillId
    improved_expression: ShortText
    alternative_expressions: list[ShortText] = Field(default_factory=list, max_length=3)
    reusable_pattern: ShortText
    pattern_chunks: list[ShortText] = Field(min_length=1, max_length=4)
    explanation: LocalizedText
    hint: LocalizedText
    hint_frame: ShortText | None = None
    new_context_question: ShortText
    new_context_example: ShortText


ExerciseKind = Literal["listen_and_repeat", "repeat_in_chunks", "complete_the_frame", "new_context"]


class Exercise(StrictModel):
    """What the learner sees for the current level. Rendered by the engine."""

    kind: ExerciseKind
    level: AssistanceLevel
    instruction: LocalizedText
    model_sentence: ShortText | None = None
    chunks: list[ShortText] | None = None
    frame: ShortText | None = None
    question: ShortText | None = None
    hint: LocalizedText | None = None
    example: ShortText | None = None
    """Another sentence using the pattern, shown when the learner asks for one."""
    pattern: ShortText
    speakable: list[ShortText] = Field(default_factory=list, max_length=6)
    """English text the learner may play with speech synthesis at this level."""
    available_requests: list[LearnerRequest] = Field(default_factory=list, max_length=4)
    """Learner controls that would change something right now; the UI shows only these."""


LessonStatus = Literal["active", "completed", "parked"]


class Lesson(StrictModel):
    """Lesson state. The server is stateless: the client sends this back each turn."""

    lesson_id: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9-]{1,64}$")]
    improvement: Improvement
    level: AssistanceLevel
    simplified: bool = False
    example_index: int = Field(default=0, ge=0, le=10)
    level_locked: bool = False
    """The learner chose "Challenge me": struggling then offers help instead of adding it."""
    hint_shown: bool = False
    attempts: int = Field(default=0, ge=0, le=100)
    consecutive_needs_help: int = Field(default=0, ge=0, le=100)
    consecutive_uncertain: int = Field(default=0, ge=0, le=100)
    status: LessonStatus = "active"
    offer_more_help: bool = False
    exercise: Exercise


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


class ProviderHealth(StrictModel):
    name: str
    model: str
    configured: bool


class HealthResponse(StrictModel):
    status: Literal["ok"]
    version: str
    transcription: ProviderHealth
    analysis: ProviderHealth
    demo_fixtures_available: bool


class TranscribeResponse(StrictModel):
    source: Literal["live"]
    provider: str
    model: str
    mode: str
    transcript: str
    language_code: str | None
    """Predominant language reported by the provider, if any."""
    duration_seconds: float | None
    """Measured locally with ffprobe; null when ffprobe is unavailable."""


class AnalyzeRequest(StrictModel):
    transcript: TranscriptText
    question: ShortText
    preferences: Preferences
    learning_context: list[SkillState] = Field(default_factory=list, max_length=12)
    demo_fixture_id: FixtureId | None = None


class ActiveSelection(StrictModel):
    """Which ranked improvements are active for each feedback depth, so the learner can
    switch depth without another AI call."""

    gentle: list[str] = Field(max_length=1)
    detailed: list[str] = Field(max_length=3)


class AnalyzeResponse(StrictModel):
    source: ResultSource
    prompt_version: str
    model: str | None
    status: Literal["ready", "needs_clarification"]
    clarification: LocalizedText | None = None
    intent_summary: str | None = None
    successes: list[Success]
    improvements: list[Improvement]
    """Every validated improvement, ranked by the coaching engine (most useful first)."""
    active_improvement_ids: ActiveSelection
    deferred_count: int = Field(ge=0)
    """Validated improvements beyond the active ones for the requested depth."""
    rejected_count: int = Field(ge=0)
    """AI suggestions dropped because they failed evidence or semantic checks."""
    lesson: Lesson | None


class EvaluateRequest(StrictModel):
    attempt_transcript: TranscriptText
    lesson: Lesson
    preferences: Preferences
    skill_state: SkillState | None = None
    demo_fixture_id: FixtureId | None = None


class Evidence(StrictModel):
    attempt_phrase: ShortText | None
    span: Span | None


class Comparison(StrictModel):
    skill_id: SkillId
    before: ShortText
    after: str = Field(max_length=2000)


ReasonCode = Literal[
    "concept_used",
    "concept_partly_used",
    "concept_missing",
    "repeated_model_sentence",
    "did_not_answer_question",
    "unclear_transcript",
    "evidence_not_found",
]

NextStep = Literal["continue", "lesson_complete", "parked"]


class EvaluateResponse(StrictModel):
    source: ResultSource
    prompt_version: str
    model: str | None
    outcome: PracticeOutcome
    demonstrated: Demonstrated
    reason_code: ReasonCode
    evidence: Evidence
    feedback: LocalizedText
    comparison: Comparison
    lesson: Lesson
    skill_state: SkillState
    next_step: NextStep


class LessonRequest(StrictModel):
    """Start a lesson on another improvement from the same analysis."""

    improvement: Improvement
    preferences: Preferences


class LessonResponse(StrictModel):
    lesson: Lesson


class AdjustRequest(StrictModel):
    lesson: Lesson
    request: LearnerRequest


class AdjustResponse(StrictModel):
    lesson: Lesson
    applied: bool
    """False when the request couldn't change anything (e.g. already at GUIDED)."""


class DemoAttempt(StrictModel):
    """One scripted practice attempt, offered while a lesson on ``skill_id`` is active."""

    label: ShortText
    transcript: TranscriptText
    fixture_id: FixtureId
    skill_id: SkillId


class DemoScenario(StrictModel):
    id: Literal["confident", "beginner"]
    title: ShortText
    description: MediumText
    preferences: Preferences
    question: ShortText
    initial_transcript: TranscriptText
    analysis_fixture_id: FixtureId
    attempts: list[DemoAttempt]


class DemoScenariosResponse(StrictModel):
    source: Literal["demo_fixture"]
    scenarios: list[DemoScenario]
