"""The adaptive coaching policy: how much help to give, what to teach, when to move on.

Everything here is a pure function of its inputs, written so that each rule can
be read, tested and argued with. The language model never decides any of it.

Assistance levels, from most to least help:

    GUIDED        hear a model sentence and repeat it (in chunks once simplified)
    HINT          say the sentence yourself from a frame and a clue
    INDEPENDENT   answer a new question with the same pattern, no model shown

Transitions after a judged attempt:

    success     GUIDED → HINT → INDEPENDENT → lesson complete
    needs_help  one step more help (INDEPENDENT → HINT → GUIDED → GUIDED in chunks);
                if the learner chose "Challenge me" the level is kept and help is
                *offered* instead; three in a row parks the lesson for review
    uncertain   nothing changes: an unclear recording is not evidence of anything
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import UTC, datetime
from typing import Final

from app.coaching import copy
from app.coaching.evidence import word_count
from app.schemas import (
    ActiveSelection,
    AssistanceLevel,
    Demonstrated,
    Exercise,
    FeedbackDepth,
    Improvement,
    LearnerRequest,
    Lesson,
    NextStep,
    PracticeOutcome,
    Preferences,
    ProgressLabel,
    SkillId,
    SkillState,
)

ACTIVE_LIMIT: Final[Mapping[FeedbackDepth, int]] = {"gentle": 1, "detailed": 3}
PARK_AFTER_CONSECUTIVE_NEEDS_HELP: Final = 3
RECENT_OUTCOMES_KEPT: Final = 5
# An independent success is an event, not mastery: a skill only drops in priority
# once it has been used independently more than once.
INDEPENDENT_SUCCESSES_TO_DEPRIORITISE: Final = 2

_MORE_HELP: Final[Mapping[AssistanceLevel, AssistanceLevel]] = {
    "independent": "hint",
    "hint": "guided",
}
_LESS_HELP: Final[Mapping[AssistanceLevel, AssistanceLevel]] = {
    "guided": "hint",
    "hint": "independent",
}


# --- choosing what to teach --------------------------------------------------------------

_IMPACT_POINTS = {"blocks_meaning": 3, "noticeable": 2, "minor": 1}
# Optional phrasing is offered after real errors and Hindi→English bridges.
_CATEGORY_POINTS = {"grammar": 2, "language_bridge": 2, "natural_expression": 0}


def priority(improvement: Improvement, history: Mapping[SkillId, SkillState]) -> int:
    points = _IMPACT_POINTS[improvement.meaning_impact] + _CATEGORY_POINTS[improvement.category]
    state = history.get(improvement.skill_id)
    if state is not None:
        if state.needs_review:
            points += 2  # it was hard last time: come back to it
        elif state.independent_successes >= INDEPENDENT_SUCCESSES_TO_DEPRIORITISE:
            points -= 3  # already used independently more than once: make room
        if state.label == "needs_another_attempt":
            points += 1
    return points


def rank_improvements(
    improvements: Iterable[Improvement], history: Mapping[SkillId, SkillState]
) -> list[Improvement]:
    """Most useful first; ties go to the shorter sentence, then to transcript order."""
    return sorted(
        improvements,
        key=lambda i: (-priority(i, history), word_count(i.improved_expression), i.span.start),
    )


def active_selection(ranked: list[Improvement]) -> ActiveSelection:
    return ActiveSelection(
        gentle=[i.id for i in ranked[: ACTIVE_LIMIT["gentle"]]],
        detailed=[i.id for i in ranked[: ACTIVE_LIMIT["detailed"]]],
    )


def history_by_skill(states: Iterable[SkillState]) -> dict[SkillId, SkillState]:
    return {state.skill_id: state for state in states}


# --- lessons -----------------------------------------------------------------------------


def start_lesson(improvement: Improvement, preferences: Preferences) -> Lesson:
    """The learner's explicit choice sets the starting point, not anything inferred.

    "One step at a time" starts fully guided. "Challenge me" starts from a hint and
    locks the level: if it gets hard, help is offered rather than imposed.
    """
    challenge = preferences.feedback_depth == "detailed"
    return _lesson(
        improvement,
        lesson_id=f"{improvement.id}-{improvement.skill_id.replace('_', '-')}",
        level="hint" if challenge else "guided",
        level_locked=challenge,
    )


def apply_outcome(lesson: Lesson, outcome: PracticeOutcome) -> tuple[Lesson, NextStep]:
    state = _state(lesson)
    state["attempts"] = min(lesson.attempts + 1, 100)

    if outcome == "uncertain":
        state["consecutive_uncertain"] = min(lesson.consecutive_uncertain + 1, 100)
        return _rebuild(lesson, state), "continue"

    state["consecutive_uncertain"] = 0
    state["offer_more_help"] = False

    if outcome == "success":
        state["consecutive_needs_help"] = 0
        if lesson.level == "independent":
            state["status"] = "completed"
            return _rebuild(lesson, state), "lesson_complete"
        _move_to(state, _LESS_HELP[lesson.level])
        return _rebuild(lesson, state), "continue"

    # needs_help
    misses = min(lesson.consecutive_needs_help + 1, 100)
    state["consecutive_needs_help"] = misses
    if misses >= PARK_AFTER_CONSECUTIVE_NEEDS_HELP:
        # No endless repetition: set it aside, mark it for review, move on.
        state["status"] = "parked"
        return _rebuild(lesson, state), "parked"
    if lesson.level_locked:
        state["offer_more_help"] = True
    elif lesson.level in _MORE_HELP:
        _move_to(state, _MORE_HELP[lesson.level])
    elif not lesson.simplified:
        state["simplified"] = True
        state["example_index"] = 0
    return _rebuild(lesson, state), "continue"


LEARNER_REQUESTS: Final[tuple[LearnerRequest, ...]] = (
    "hint",
    "easier",
    "another_example",
    "challenge",
)


def can_apply(
    request: LearnerRequest,
    improvement: Improvement,
    *,
    level: AssistanceLevel,
    simplified: bool,
    hint_shown: bool,
    active: bool = True,
) -> bool:
    """Whether a learner control would change anything. The UI only offers these."""
    if not active:
        return False
    if request == "hint":
        # GUIDED shows the whole sentence and HINT already shows the clue.
        return level == "independent" and not hint_shown
    if request == "easier":
        return level in _MORE_HELP or not simplified
    if request == "challenge":
        return level in _LESS_HELP
    pool = _example_pool(improvement, level)
    if level == "guided":
        return not simplified and len(pool) >= 2
    return bool(pool)


def apply_learner_request(lesson: Lesson, request: LearnerRequest) -> tuple[Lesson, bool]:
    """Apply a learner control. Returns the lesson and whether anything changed."""
    improvement = lesson.improvement
    if not can_apply(
        request,
        improvement,
        level=lesson.level,
        simplified=lesson.simplified,
        hint_shown=lesson.hint_shown,
        active=lesson.status == "active",
    ):
        return lesson, False
    state = _state(lesson)

    if request == "hint":
        state["hint_shown"] = True
    elif request == "easier":
        if lesson.level in _MORE_HELP:
            _move_to(state, _MORE_HELP[lesson.level])
        else:
            state["simplified"] = True
            state["example_index"] = 0
        state["level_locked"] = False
        state["offer_more_help"] = False
    elif request == "challenge":
        _move_to(state, _LESS_HELP[lesson.level])
        state["level_locked"] = True
        state["offer_more_help"] = False
    else:  # another_example
        pool = _example_pool(improvement, lesson.level)
        if lesson.level == "guided":
            state["example_index"] = (lesson.example_index + 1) % len(pool)
        else:
            state["example_index"] = lesson.example_index % len(pool) + 1

    return _rebuild(lesson, state), True


def refresh(lesson: Lesson) -> Lesson:
    """Re-render a lesson received from the client, so its exercise matches its state."""
    return _rebuild(lesson, _state(lesson))


def help_used_at_independent(lesson: Lesson) -> bool:
    return lesson.level == "independent" and (lesson.hint_shown or lesson.example_index > 0)


# --- learning history --------------------------------------------------------------------


def update_skill(
    previous: SkillState | None,
    lesson_after: Lesson,
    outcome: PracticeOutcome,
    demonstrated: Demonstrated,
    now: datetime | None = None,
) -> SkillState:
    skill_id = lesson_after.improvement.skill_id
    state = previous if previous is not None and previous.skill_id == skill_id else None
    guided = state.guided_successes if state else 0
    independent = state.independent_successes if state else 0
    needs_review = state.needs_review if state else False
    label: ProgressLabel = state.label if state else "practicing"

    if outcome == "success":
        if demonstrated == "independent_application":
            independent += 1
            needs_review = False
            label = "used_independently"
        else:
            guided += 1
            label = "completed_with_help"
    elif outcome == "needs_help":
        label = "needs_another_attempt"
        if lesson_after.status == "parked":
            needs_review = True
    # uncertain: counted in recent outcomes, but no label change (it isn't evidence)

    recent = [*(state.recent_outcomes if state else []), outcome][-RECENT_OUTCOMES_KEPT:]
    return SkillState(
        skill_id=skill_id,
        level=lesson_after.level,
        guided_successes=min(guided, 10_000),
        independent_successes=min(independent, 10_000),
        recent_outcomes=recent,
        needs_review=needs_review,
        label=label,
        updated_at=(now or datetime.now(UTC)).isoformat(timespec="seconds"),
    )


# --- rendering ---------------------------------------------------------------------------


def render_exercise(
    improvement: Improvement,
    level: AssistanceLevel,
    *,
    simplified: bool = False,
    example_index: int = 0,
    hint_shown: bool = False,
    active: bool = True,
) -> Exercise:
    exercise = _render(improvement, level, simplified, example_index, hint_shown)
    available = [
        request
        for request in LEARNER_REQUESTS
        if can_apply(
            request,
            improvement,
            level=level,
            simplified=simplified,
            hint_shown=hint_shown,
            active=active,
        )
    ]
    return exercise.model_copy(update={"available_requests": available})


def _render(
    improvement: Improvement,
    level: AssistanceLevel,
    simplified: bool,
    example_index: int,
    hint_shown: bool,
) -> Exercise:
    pattern = improvement.reusable_pattern

    if level == "guided":
        if simplified:
            chunks = improvement.pattern_chunks
            sentence = improvement.improved_expression
            return Exercise(
                kind="repeat_in_chunks",
                level=level,
                instruction=copy.REPEAT_IN_CHUNKS,
                model_sentence=sentence,
                chunks=chunks,
                pattern=pattern,
                speakable=[*chunks, sentence] if len(chunks) > 1 else [sentence],
            )
        pool = _example_pool(improvement, level)
        sentence = pool[example_index % len(pool)]
        return Exercise(
            kind="listen_and_repeat",
            level=level,
            instruction=copy.LISTEN_AND_REPEAT,
            model_sentence=sentence,
            pattern=pattern,
            speakable=[sentence],
        )

    pool = _example_pool(improvement, level)
    example = pool[(example_index - 1) % len(pool)] if example_index > 0 and pool else None

    if level == "hint":
        return Exercise(
            kind="complete_the_frame",
            level=level,
            instruction=copy.COMPLETE_THE_FRAME,
            frame=improvement.hint_frame or pattern,
            hint=improvement.hint,
            example=example,
            pattern=pattern,
            # No model audio: the point of this step is recalling it.
            speakable=[example] if example else [],
        )

    question = improvement.new_context_question
    return Exercise(
        kind="new_context",
        level=level,
        instruction=copy.NEW_CONTEXT,
        question=question,
        hint=improvement.hint if hint_shown else None,
        example=example,
        pattern=pattern,
        speakable=[question, example] if example else [question],
    )


def _example_pool(improvement: Improvement, level: AssistanceLevel) -> list[str]:
    alternatives = improvement.alternative_expressions
    if level == "guided":
        return [improvement.improved_expression, *alternatives]
    if level == "hint":
        # The same pattern in a different situation, so the frame still needs recall.
        return [improvement.new_context_example, *alternatives]
    # Independent: sentences from the learner's own answer, never an answer to the
    # new question.
    return [*alternatives, improvement.improved_expression]


# --- internals ---------------------------------------------------------------------------

_STATE_FIELDS = (
    "lesson_id",
    "level",
    "simplified",
    "example_index",
    "level_locked",
    "hint_shown",
    "attempts",
    "consecutive_needs_help",
    "consecutive_uncertain",
    "status",
    "offer_more_help",
)


def _state(lesson: Lesson) -> dict[str, object]:
    return {name: getattr(lesson, name) for name in _STATE_FIELDS}


def _move_to(state: dict[str, object], level: AssistanceLevel) -> None:
    state["level"] = level
    state["simplified"] = False
    state["example_index"] = 0
    state["hint_shown"] = False


def _rebuild(lesson: Lesson, state: dict[str, object]) -> Lesson:
    return _lesson(lesson.improvement, **state)


def _lesson(improvement: Improvement, **state: object) -> Lesson:
    """Build a lesson and (re)render its exercise from state alone.

    The exercise sent back by the client is never trusted; it is always rendered
    again from the lesson state.
    """
    draft = Lesson.model_validate(
        {
            "improvement": improvement,
            "exercise": render_exercise(improvement, "guided"),
            **state,
        }
    )
    exercise = render_exercise(
        improvement,
        draft.level,
        simplified=draft.simplified,
        example_index=draft.example_index,
        hint_shown=draft.hint_shown,
        active=draft.status == "active",
    )
    return draft.model_copy(update={"exercise": exercise})
