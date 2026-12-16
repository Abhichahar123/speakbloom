"""Judging practice attempts: rule-only decisions and checks on the model's verdict."""

from __future__ import annotations

import json
from typing import Any

import pytest

from app.coaching import copy
from app.coaching.evaluation import judge, rule_judgement
from app.coaching.policy import apply_learner_request, refresh, start_lesson
from app.errors import AppError
from app.schemas import Improvement, Lesson, Preferences
from app.services.practice_evaluation import EVALUATION_SCHEMA
from tests.factories import SCENARIO_B, grounded_improvement, raw_bridge, raw_text

GENTLE = Preferences(feedback_depth="gentle", explanation_language="en")
GRAMMAR = grounded_improvement()
BRIDGE = grounded_improvement(raw_bridge(), SCENARIO_B)


def at(level: str, improvement: Improvement = GRAMMAR, **state: object) -> Lesson:
    lesson = start_lesson(improvement, GENTLE)
    return refresh(lesson.model_copy(update={"level": level, **state}))


def verdict(**overrides: Any) -> dict[str, Any]:
    raw: dict[str, Any] = {
        "target_used": "yes",
        "evidence_phrase": "my best friend belongs to Jaipur",
        "answers_question": True,
        "uses_hindi_for_target": False,
        "transcript_clarity": "clear",
        "feedback": raw_text(
            "You used 'belongs to' for your friend's city.",
            "आपने दोस्त के शहर के लिए 'belongs to' इस्तेमाल किया।",
            "Aapne dost ke shehar ke liye 'belongs to' use kiya.",
        ),
    }
    raw.update(overrides)
    return raw


NEW_ANSWER = "Hmm, my best friend belongs to Jaipur."


# --- decided by rules, no model call ---------------------------------------------------


def test_guided_repetition_of_the_model_sentence_is_a_guided_success() -> None:
    result = rule_judgement(at("guided"), "I belong to Delhi.")
    assert result is not None and result.decided_by_rules
    assert (result.outcome, result.demonstrated, result.reason_code) == (
        "success",
        "guided_repetition",
        "concept_used",
    )
    assert result.evidence.attempt_phrase == "I belong to Delhi"
    assert result.feedback == copy.said_correctly("I belong to Delhi")


def test_chunks_then_full_sentence_counts_at_guided() -> None:
    attempt = "I like. Software development. I like software development."
    result = rule_judgement(at("guided", BRIDGE, simplified=True), attempt)
    assert result is not None and result.outcome == "success"


def test_accepted_alternative_at_hint_is_assisted_recall() -> None:
    result = rule_judgement(at("hint"), "I'm from Delhi")
    assert result is not None
    assert (result.outcome, result.demonstrated) == ("success", "assisted_recall")


def test_repeating_the_practice_sentence_at_independent_is_not_application() -> None:
    result = rule_judgement(at("independent"), "I belong to Delhi.")
    assert result is not None
    assert (result.outcome, result.demonstrated, result.reason_code) == (
        "needs_help",
        "not_yet",
        "repeated_model_sentence",
    )


def test_original_hindi_again_needs_help_without_shame() -> None:
    result = rule_judgement(at("guided", BRIDGE), "Mujhe software development pasand hai.")
    assert result is not None
    assert (result.outcome, result.reason_code) == ("needs_help", "concept_missing")
    assert result.feedback == copy.still_in_hindi("I like ____.")
    assert "wrong" not in result.feedback.en.lower()


def test_original_error_again_needs_help() -> None:
    result = rule_judgement(at("hint"), "I am belong to Delhi.")
    assert result is not None and result.reason_code == "concept_missing"
    assert result.feedback == copy.same_as_before("I belong to ____.")


def test_anything_else_goes_to_the_model() -> None:
    assert rule_judgement(at("guided"), "I am from Delhi only.") is None
    assert rule_judgement(at("independent"), NEW_ANSWER) is None
    # A longer answer that includes the practice sentence may still apply the pattern.
    assert rule_judgement(at("independent"), "I belong to Delhi and he belongs to Agra.") is None


# --- the model's verdict, checked ------------------------------------------------------


def test_grounded_new_context_answer_is_independent_application() -> None:
    result = judge(verdict(), at("independent"), NEW_ANSWER)
    assert (result.outcome, result.demonstrated, result.reason_code) == (
        "success",
        "independent_application",
        "concept_used",
    )
    assert result.evidence.attempt_phrase == "my best friend belongs to Jaipur"
    assert NEW_ANSWER[result.evidence.span.start : result.evidence.span.end] == (  # type: ignore[union-attr]
        "my best friend belongs to Jaipur"
    )
    assert result.feedback.en.startswith("You used")
    assert not result.decided_by_rules


def test_valid_alternative_wording_is_accepted() -> None:
    attempt = "My friend is from Jaipur."
    result = judge(verdict(evidence_phrase="My friend is from Jaipur"), at("independent"), attempt)
    assert result.outcome == "success"


def test_success_after_asking_for_help_is_assisted_not_independent() -> None:
    lesson, _ = apply_learner_request(at("independent"), "hint")
    result = judge(verdict(), lesson, NEW_ANSWER)
    assert (result.outcome, result.demonstrated) == ("success", "assisted_recall")


def test_quote_not_in_the_attempt_makes_it_uncertain_not_a_success() -> None:
    result = judge(
        verdict(evidence_phrase="my sister belongs to Pune"), at("independent"), NEW_ANSWER
    )
    assert (result.outcome, result.reason_code) == ("uncertain", "evidence_not_found")
    assert result.evidence.span is None
    assert result.feedback == copy.EVIDENCE_NOT_FOUND


def test_missing_quote_with_a_yes_is_uncertain() -> None:
    result = judge(verdict(evidence_phrase=None), at("independent"), NEW_ANSWER)
    assert result.outcome == "uncertain"


@pytest.mark.parametrize(
    "overrides", [{"target_used": "cannot_tell"}, {"transcript_clarity": "unclear"}]
)
def test_unclear_attempts_are_uncertain(overrides: dict[str, Any]) -> None:
    result = judge(verdict(**overrides), at("hint"), NEW_ANSWER)
    assert (result.outcome, result.demonstrated, result.reason_code) == (
        "uncertain",
        "unclear",
        "unclear_transcript",
    )


def test_yes_with_the_target_still_in_hindi_is_partly() -> None:
    attempt = "Mujhe dosa pasand hai"
    result = judge(
        verdict(evidence_phrase="Mujhe dosa pasand hai"), at("independent", BRIDGE), attempt
    )
    assert (result.outcome, result.reason_code) == ("needs_help", "concept_partly_used")
    result = judge(
        verdict(evidence_phrase="I like dosa", uses_hindi_for_target=True),
        at("independent", BRIDGE),
        "I like dosa, bahut",
    )
    assert result.reason_code == "concept_partly_used"


def test_evidence_inside_a_copied_sentence_is_repetition() -> None:
    attempt = "I belong to Delhi. Yes."
    result = judge(verdict(evidence_phrase="I belong to Delhi"), at("independent"), attempt)
    assert (result.outcome, result.reason_code) == ("needs_help", "repeated_model_sentence")


def test_not_answering_the_new_question_needs_help() -> None:
    attempt = "My brother belongs to the cricket team."
    result = judge(
        verdict(evidence_phrase="My brother belongs to", answers_question=False),
        at("independent"),
        attempt,
    )
    assert (result.outcome, result.reason_code) == ("needs_help", "did_not_answer_question")
    assert result.feedback == copy.DID_NOT_ANSWER_QUESTION


def test_answers_question_is_only_required_at_independent() -> None:
    attempt = "Okay, I belong to Delhi city."
    result = judge(
        verdict(evidence_phrase="I belong to Delhi", answers_question=False), at("hint"), attempt
    )
    assert result.outcome == "success"


@pytest.mark.parametrize(
    ("used", "reason"), [("partly", "concept_partly_used"), ("no", "concept_missing")]
)
def test_partly_and_no_need_help_with_the_models_specific_feedback(used: str, reason: str) -> None:
    result = judge(verdict(target_used=used, evidence_phrase=None), at("hint"), "I am Delhi.")
    assert (result.outcome, result.reason_code) == ("needs_help", reason)
    assert result.feedback.en.startswith("You used")


def test_model_hindi_without_devanagari_falls_back_to_hinglish() -> None:
    feedback = raw_text("Good.", "Accha hai.", "Accha hai.")
    result = judge(verdict(feedback=feedback), at("independent"), NEW_ANSWER)
    assert result.feedback.hi == "Accha hai."


@pytest.mark.parametrize("raw", [None, {}, verdict(target_used="maybe"), verdict(feedback="hi")])
def test_malformed_verdict_is_a_provider_error(raw: Any) -> None:
    with pytest.raises(AppError) as caught:
        judge(raw, at("hint"), NEW_ANSWER)
    assert caught.value.code == "provider_bad_output"


def test_evaluation_schema_is_self_contained() -> None:
    text = json.dumps(EVALUATION_SCHEMA)
    assert "$ref" not in text and "$defs" not in text
    assert EVALUATION_SCHEMA["properties"]["evidence_phrase"]["type"] == ["string", "null"]
    assert set(EVALUATION_SCHEMA["required"]) == {
        "target_used",
        "evidence_phrase",
        "answers_question",
        "uses_hindi_for_target",
        "transcript_clarity",
        "feedback",
    }
