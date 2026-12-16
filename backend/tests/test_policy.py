"""The coaching policy, rule by rule. Pure functions: no HTTP, no AI."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from app.coaching.policy import (
    active_selection,
    apply_learner_request,
    apply_outcome,
    help_used_at_independent,
    history_by_skill,
    priority,
    rank_improvements,
    refresh,
    start_lesson,
    update_skill,
)
from app.schemas import Improvement, Lesson, Preferences, SkillState
from tests.factories import (
    SCENARIO_B,
    grounded_improvement,
    natural_improvement,
    raw_bridge,
)

GENTLE = Preferences(feedback_depth="gentle", explanation_language="hinglish")
DETAILED = Preferences(feedback_depth="detailed", explanation_language="en")


@pytest.fixture
def grammar() -> Improvement:
    return grounded_improvement()


@pytest.fixture
def bridge() -> Improvement:
    return grounded_improvement(raw_bridge(), SCENARIO_B)


def lesson_at(improvement: Improvement, level: str, **state: object) -> Lesson:
    lesson = start_lesson(improvement, GENTLE)
    return refresh(lesson.model_copy(update={"level": level, **state}))


# --- choosing what to teach --------------------------------------------------------------


def test_real_error_outranks_optional_phrasing(grammar: Improvement) -> None:
    natural = grounded_improvement(natural_improvement()).model_copy(update={"id": "imp-2"})
    ranked = rank_improvements([natural, grammar], {})
    assert [i.category for i in ranked] == ["grammar", "natural_expression"]


def test_ties_go_to_the_shorter_sentence_then_transcript_order() -> None:
    long_one = grounded_improvement(
        raw_bridge(
            source_phrase="Maine graduation complete kiya hai last year",
            skill_id="educational_background",
            improved_expression="I completed my graduation last year.",
            alternative_expressions=[],
            reusable_pattern="I completed ____ last year.",
            pattern_chunks=["I completed my graduation", "last year."],
            hint_frame=None,
        ),
        SCENARIO_B,
    ).model_copy(update={"id": "imp-1"})
    name = grounded_improvement(
        raw_bridge(
            source_phrase="Mera naam Priya hai",
            skill_id="self_introduction",
            improved_expression="My name is Priya.",
            alternative_expressions=[],
            reusable_pattern="My name is ____.",
            pattern_chunks=["My name is", "Priya."],
            hint_frame=None,
        ),
        SCENARIO_B,
    ).model_copy(update={"id": "imp-2"})
    likes = grounded_improvement(raw_bridge(), SCENARIO_B).model_copy(update={"id": "imp-3"})
    ranked = rank_improvements([likes, long_one, name], {})
    # name and likes are both 4 words; "Mera naam" comes first in the transcript.
    assert [i.id for i in ranked] == ["imp-2", "imp-3", "imp-1"]


def skill(skill_id: str = "describing_location", **fields: object) -> SkillState:
    return SkillState.model_validate({"skill_id": skill_id, "level": "hint", **fields})


def test_history_brings_back_skills_marked_for_review(grammar: Improvement) -> None:
    natural = grounded_improvement(natural_improvement()).model_copy(update={"id": "imp-2"})
    assert (priority(grammar, {}), priority(natural, {})) == (4, 1)
    review = history_by_skill([skill("educational_background", needs_review=True)])
    assert priority(natural, review) == 3
    history = history_by_skill(
        [
            skill("educational_background", needs_review=True, label="needs_another_attempt"),
            skill("describing_location", independent_successes=2),
        ]
    )
    assert (priority(natural, history), priority(grammar, history)) == (4, 1)
    assert [i.id for i in rank_improvements([grammar, natural], history)] == ["imp-2", "imp-1"]


def test_one_independent_success_is_not_mastery(grammar: Improvement) -> None:
    once = history_by_skill([skill(independent_successes=1, label="used_independently")])
    assert priority(grammar, once) == priority(grammar, {}) == 4
    twice = history_by_skill([skill(independent_successes=2, label="used_independently")])
    assert priority(grammar, twice) == 1


def test_gentle_activates_one_and_detailed_up_to_three(grammar: Improvement) -> None:
    items = [grammar.model_copy(update={"id": f"imp-{n}"}) for n in range(1, 5)]
    selection = active_selection(items)
    assert selection.gentle == ["imp-1"]
    assert selection.detailed == ["imp-1", "imp-2", "imp-3"]
    assert active_selection([]).gentle == []


# --- starting points ---------------------------------------------------------------------


def test_one_step_at_a_time_starts_fully_guided(bridge: Improvement) -> None:
    lesson = start_lesson(bridge, GENTLE)
    assert (lesson.level, lesson.level_locked, lesson.status) == ("guided", False, "active")
    assert lesson.exercise.kind == "listen_and_repeat"
    assert lesson.exercise.model_sentence == "I like software development."
    assert lesson.exercise.speakable == ["I like software development."]


def test_challenge_me_starts_from_a_hint_and_locks_the_level(grammar: Improvement) -> None:
    lesson = start_lesson(grammar, DETAILED)
    assert (lesson.level, lesson.level_locked) == ("hint", True)
    exercise = lesson.exercise
    assert exercise.kind == "complete_the_frame"
    assert exercise.frame == "I ___ to Delhi."
    assert exercise.hint == grammar.hint
    assert exercise.model_sentence is None
    assert exercise.speakable == []  # recall, not repetition


# --- outcomes ----------------------------------------------------------------------------


def test_success_reduces_help_one_step_at_a_time(bridge: Improvement) -> None:
    lesson = start_lesson(bridge, GENTLE)
    lesson, step = apply_outcome(lesson, "success")
    assert (lesson.level, step) == ("hint", "continue")
    lesson, step = apply_outcome(lesson, "success")
    assert (lesson.level, step) == ("independent", "continue")
    assert lesson.exercise.kind == "new_context"
    assert lesson.exercise.question == "What food do you like?"
    lesson, step = apply_outcome(lesson, "success")
    assert (lesson.status, step) == ("completed", "lesson_complete")
    assert lesson.attempts == 3


def test_needs_help_adds_help_one_step_at_a_time(grammar: Improvement) -> None:
    lesson = lesson_at(grammar, "independent")
    lesson, _ = apply_outcome(lesson, "needs_help")
    assert lesson.level == "hint"
    lesson, _ = apply_outcome(lesson, "needs_help")
    assert lesson.level == "guided" and not lesson.simplified


def test_struggling_at_guided_breaks_the_sentence_into_chunks(bridge: Improvement) -> None:
    lesson = start_lesson(bridge, GENTLE)
    lesson, step = apply_outcome(lesson, "needs_help")
    assert step == "continue"
    assert (lesson.level, lesson.simplified) == ("guided", True)
    exercise = lesson.exercise
    assert exercise.kind == "repeat_in_chunks"
    assert exercise.chunks == ["I like", "software development."]
    assert exercise.speakable == ["I like", "software development.", "I like software development."]


def test_three_misses_in_a_row_park_the_lesson_instead_of_repeating(bridge: Improvement) -> None:
    lesson = start_lesson(bridge, GENTLE)
    lesson, _ = apply_outcome(lesson, "needs_help")
    lesson, step = apply_outcome(lesson, "needs_help")
    assert (lesson.status, step, lesson.simplified) == ("active", "continue", True)
    lesson, step = apply_outcome(lesson, "needs_help")
    assert (lesson.status, step) == ("parked", "parked")


def test_success_resets_the_miss_counter(bridge: Improvement) -> None:
    lesson = start_lesson(bridge, GENTLE)
    lesson, _ = apply_outcome(lesson, "needs_help")
    lesson, _ = apply_outcome(lesson, "needs_help")
    lesson, _ = apply_outcome(lesson, "success")
    assert lesson.consecutive_needs_help == 0
    assert lesson.level == "hint" and not lesson.simplified


@pytest.mark.parametrize("level", ["guided", "hint", "independent"])
def test_uncertain_never_changes_the_level(grammar: Improvement, level: str) -> None:
    lesson = lesson_at(grammar, level, simplified=level == "guided", consecutive_needs_help=1)
    after, step = apply_outcome(lesson, "uncertain")
    assert step == "continue"
    assert (after.level, after.simplified, after.status) == (
        lesson.level,
        lesson.simplified,
        "active",
    )
    assert after.consecutive_needs_help == 1  # not a miss, and not a success either
    assert after.consecutive_uncertain == 1
    assert after.exercise == lesson.exercise


def test_uncertain_never_parks(grammar: Improvement) -> None:
    lesson = start_lesson(grammar, GENTLE)
    for _ in range(6):
        lesson, step = apply_outcome(lesson, "uncertain")
    assert (lesson.status, step) == ("active", "continue")


def test_challenge_me_offers_help_instead_of_imposing_it(grammar: Improvement) -> None:
    lesson = start_lesson(grammar, DETAILED)
    lesson, _ = apply_outcome(lesson, "needs_help")
    assert (lesson.level, lesson.offer_more_help) == ("hint", True)
    lesson, _ = apply_outcome(lesson, "success")
    assert (lesson.level, lesson.offer_more_help, lesson.level_locked) == (
        "independent",
        False,
        True,
    )


def test_locked_lessons_still_park_after_three_misses(grammar: Improvement) -> None:
    lesson = start_lesson(grammar, DETAILED)
    for _ in range(3):
        lesson, step = apply_outcome(lesson, "needs_help")
    assert (lesson.level, lesson.status, step) == ("hint", "parked", "parked")


# --- learner controls --------------------------------------------------------------------


def test_hint_is_only_offered_where_it_adds_something(grammar: Improvement) -> None:
    for level in ("guided", "hint"):
        lesson = lesson_at(grammar, level)
        assert apply_learner_request(lesson, "hint") == (lesson, False)
    lesson = lesson_at(grammar, "independent")
    assert lesson.exercise.hint is None
    after, applied = apply_learner_request(lesson, "hint")
    assert applied and after.exercise.hint == grammar.hint
    assert help_used_at_independent(after)
    assert apply_learner_request(after, "hint")[1] is False


def test_make_it_easier_steps_down_and_unlocks(grammar: Improvement) -> None:
    lesson = start_lesson(grammar, DETAILED)  # hint, locked
    lesson, applied = apply_learner_request(lesson, "easier")
    assert applied and (lesson.level, lesson.level_locked) == ("guided", False)
    lesson, applied = apply_learner_request(lesson, "easier")
    assert applied and lesson.simplified
    assert apply_learner_request(lesson, "easier")[1] is False


def test_challenge_steps_up_and_locks(bridge: Improvement) -> None:
    lesson = start_lesson(bridge, GENTLE)
    lesson, _ = apply_outcome(lesson, "needs_help")  # simplified
    lesson, applied = apply_learner_request(lesson, "challenge")
    assert applied and (lesson.level, lesson.simplified, lesson.level_locked) == (
        "hint",
        False,
        True,
    )
    lesson, applied = apply_learner_request(lesson, "challenge")
    assert applied and lesson.level == "independent"
    assert apply_learner_request(lesson, "challenge")[1] is False


def test_another_example_cycles_model_sentences_at_guided(grammar: Improvement) -> None:
    lesson = start_lesson(grammar, GENTLE)
    seen = [lesson.exercise.model_sentence]
    for _ in range(3):
        lesson, applied = apply_learner_request(lesson, "another_example")
        assert applied
        seen.append(lesson.exercise.model_sentence)
    assert seen == [
        "I belong to Delhi.",
        "I'm from Delhi.",
        "I come from Delhi.",
        "I belong to Delhi.",
    ]


def test_another_example_at_hint_shows_the_pattern_elsewhere(grammar: Improvement) -> None:
    lesson = lesson_at(grammar, "hint")
    assert lesson.exercise.example is None
    lesson, _ = apply_learner_request(lesson, "another_example")
    assert lesson.exercise.example == "My best friend belongs to Jaipur."
    assert lesson.exercise.speakable == ["My best friend belongs to Jaipur."]
    lesson, _ = apply_learner_request(lesson, "another_example")
    assert lesson.exercise.example == "I'm from Delhi."


def test_example_at_independent_never_answers_the_new_question(grammar: Improvement) -> None:
    lesson = lesson_at(grammar, "independent")
    examples = set()
    for _ in range(5):
        lesson, _ = apply_learner_request(lesson, "another_example")
        examples.add(lesson.exercise.example)
    assert grammar.new_context_example not in examples
    assert examples == {"I'm from Delhi.", "I come from Delhi.", "I belong to Delhi."}
    assert help_used_at_independent(lesson)


def test_controls_do_nothing_on_a_finished_lesson(grammar: Improvement) -> None:
    lesson = lesson_at(grammar, "independent")
    finished, _ = apply_outcome(lesson, "success")
    for request in ("hint", "easier", "another_example", "challenge"):
        assert apply_learner_request(finished, request) == (finished, False)


def test_level_change_clears_examples_and_hints(grammar: Improvement) -> None:
    lesson = lesson_at(grammar, "independent")
    lesson, _ = apply_learner_request(lesson, "hint")
    lesson, _ = apply_learner_request(lesson, "another_example")
    lesson, _ = apply_learner_request(lesson, "easier")
    assert (lesson.level, lesson.hint_shown, lesson.example_index) == ("hint", False, 0)


def test_client_exercise_is_never_trusted(grammar: Improvement) -> None:
    lesson = start_lesson(grammar, GENTLE)
    tampered = lesson.model_copy(
        update={"exercise": lesson.exercise.model_copy(update={"model_sentence": "Anything."})}
    )
    assert refresh(tampered).exercise == lesson.exercise


# --- learning history --------------------------------------------------------------------

NOW = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)


def test_skill_history_records_counts_and_honest_labels(grammar: Improvement) -> None:
    lesson = start_lesson(grammar, GENTLE)
    after, _ = apply_outcome(lesson, "success")
    state = update_skill(None, after, "success", "guided_repetition", NOW)
    assert (state.guided_successes, state.independent_successes) == (1, 0)
    assert state.label == "completed_with_help"
    assert state.level == "hint"
    assert state.updated_at == "2026-12-16T12:00:00+00:00"

    state = update_skill(state, after, "needs_help", "not_yet", NOW)
    assert state.label == "needs_another_attempt" and not state.needs_review

    state = update_skill(state, after, "uncertain", "unclear", NOW)
    assert state.label == "needs_another_attempt"  # uncertain is not evidence

    state = update_skill(state, after, "success", "independent_application", NOW)
    assert (state.independent_successes, state.label) == (1, "used_independently")
    assert state.recent_outcomes == ["success", "needs_help", "uncertain", "success"]


def test_parking_marks_for_review_and_independent_success_clears_it(grammar: Improvement) -> None:
    lesson = lesson_at(grammar, "guided", simplified=True, consecutive_needs_help=2)
    parked, _ = apply_outcome(lesson, "needs_help")
    state = update_skill(None, parked, "needs_help", "not_yet", NOW)
    assert state.needs_review
    state = update_skill(
        state, lesson_at(grammar, "independent"), "success", "independent_application", NOW
    )
    assert not state.needs_review


def test_recent_outcomes_are_bounded(grammar: Improvement) -> None:
    lesson = start_lesson(grammar, GENTLE)
    state = None
    for _ in range(8):
        state = update_skill(state, lesson, "uncertain", "unclear", NOW)
    assert state is not None and len(state.recent_outcomes) == 5


def test_history_for_another_skill_is_not_mixed_in(grammar: Improvement) -> None:
    other = skill("expressing_preferences", guided_successes=7)
    state = update_skill(other, start_lesson(grammar, GENTLE), "success", "guided_repetition", NOW)
    assert (state.skill_id, state.guided_successes) == ("describing_location", 1)


# --- scenario B, end to end through the rules ---------------------------------------------


def test_beginner_who_keeps_switching_to_hindi_gets_more_help_then_progresses(
    bridge: Improvement,
) -> None:
    lesson = start_lesson(bridge, GENTLE)
    assert lesson.exercise.kind == "listen_and_repeat"
    # Attempt 1 still in Hindi → smaller parts, same lesson, no score.
    lesson, step = apply_outcome(lesson, "needs_help")
    assert (lesson.exercise.kind, step) == ("repeat_in_chunks", "continue")
    # Attempt 2 repeats the chunks → guided success → recall from a frame.
    lesson, _ = apply_outcome(lesson, "success")
    assert lesson.exercise.kind == "complete_the_frame"
    assert lesson.exercise.frame == "I ___ software development."
    # Attempt 3 recalls it → new question, no model sentence shown.
    lesson, _ = apply_outcome(lesson, "success")
    assert lesson.exercise.kind == "new_context"
    assert lesson.exercise.model_sentence is None
    assert "I like software development." not in lesson.exercise.speakable


def test_offered_controls_are_exactly_those_that_change_something(grammar: Improvement) -> None:
    """No decorative controls: the exercise lists a request iff applying it changes the lesson."""
    states = [
        lesson_at(grammar, "guided"),
        lesson_at(grammar, "guided", simplified=True),
        lesson_at(grammar, "hint"),
        lesson_at(grammar, "independent"),
        lesson_at(grammar, "independent", hint_shown=True),
        apply_outcome(lesson_at(grammar, "independent"), "success")[0],  # completed
    ]
    no_alternatives = grounded_improvement(raw_bridge(alternative_expressions=[]), SCENARIO_B)
    states.append(start_lesson(no_alternatives, GENTLE))
    for lesson in states:
        for request in ("hint", "easier", "another_example", "challenge"):
            _, applied = apply_learner_request(lesson, request)
            offered = request in lesson.exercise.available_requests
            assert offered == applied, (lesson.level, lesson.simplified, request)
    assert states[0].exercise.available_requests == ["easier", "another_example", "challenge"]
    assert states[-2].exercise.available_requests == []
    assert "another_example" not in states[-1].exercise.available_requests
