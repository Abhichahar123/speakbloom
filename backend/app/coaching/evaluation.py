"""Decide the outcome of one practice attempt.

The model only reports what it sees (was the target used, where, in which
language). This module turns that into an outcome with rules, and some attempts
are decided by rules alone, with no model call:

- the attempt contains the model sentence or an accepted alternative at the
  GUIDED or HINT step → success;
- at the INDEPENDENT step, the attempt just repeats the practice sentence
  → needs help (repeating is not applying);
- the attempt repeats the learner's original phrase → needs help.

Model verdicts are overruled when the evidence doesn't hold up: a quote that is
not in the attempt makes the outcome *uncertain*, never a success.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from pydantic import ValidationError

from app.coaching import copy
from app.coaching.evidence import find_phrase, hindi_share, same_words, word_count
from app.coaching.policy import help_used_at_independent
from app.coaching.validation import HINDI_SHARE_LIMIT, fix_localized
from app.errors import provider_bad_output
from app.schemas import (
    Demonstrated,
    Evidence,
    Lesson,
    LocalizedText,
    PracticeOutcome,
    ReasonCode,
    Span,
)
from app.services.practice_evaluation import RawEvaluation

logger = logging.getLogger("speakbloom.evaluation")


@dataclass(frozen=True)
class Judgement:
    outcome: PracticeOutcome
    demonstrated: Demonstrated
    reason_code: ReasonCode
    evidence: Evidence
    feedback: LocalizedText
    decided_by_rules: bool


RULES_VERSION = "rules-v1"
"""Reported as the prompt version when rules alone decided an attempt."""

NO_EVIDENCE = Evidence(attempt_phrase=None, span=None)


def accepted_sentences(lesson: Lesson) -> list[str]:
    improvement = lesson.improvement
    return [improvement.improved_expression, *improvement.alternative_expressions]


def success_kind(lesson: Lesson) -> Demonstrated:
    if lesson.level == "guided":
        return "guided_repetition"
    if lesson.level == "hint" or help_used_at_independent(lesson):
        return "assisted_recall"
    return "independent_application"


def rule_judgement(lesson: Lesson, attempt: str) -> Judgement | None:
    """Cases that need no language model. None means: ask the model."""
    improvement = lesson.improvement
    pattern = improvement.reusable_pattern

    for sentence in accepted_sentences(lesson):
        span = find_phrase(attempt, sentence)
        if span is None:
            continue
        if lesson.level == "independent":
            if same_words(attempt, sentence):
                return _rules(
                    "needs_help",
                    "not_yet",
                    "repeated_model_sentence",
                    _evidence(attempt, span),
                    copy.REPEATED_MODEL_SENTENCE,
                )
            continue  # a longer answer may still apply the pattern; let the model judge
        return _rules(
            "success",
            success_kind(lesson),
            "concept_used",
            _evidence(attempt, span),
            copy.said_correctly(attempt[span.start : span.end]),
        )

    original = improvement.source_phrase
    span = find_phrase(attempt, original)
    if span is not None and word_count(original) >= 2:
        feedback = (
            copy.still_in_hindi(pattern)
            if improvement.category == "language_bridge"
            else copy.same_as_before(pattern)
        )
        return _rules(
            "needs_help", "not_yet", "concept_missing", _evidence(attempt, span), feedback
        )
    return None


def judge(raw: Any, lesson: Lesson, attempt: str) -> Judgement:
    try:
        verdict = RawEvaluation.model_validate(raw)
    except ValidationError:
        logger.warning("evaluation output failed validation")
        raise provider_bad_output("Checking your answer") from None

    model_feedback = fix_localized(verdict.feedback)
    pattern = lesson.improvement.reusable_pattern

    if verdict.transcript_clarity == "unclear" or verdict.target_used == "cannot_tell":
        return _judgement(
            "uncertain", "unclear", "unclear_transcript", NO_EVIDENCE, copy.UNCLEAR_ATTEMPT
        )

    span = find_phrase(attempt, verdict.evidence_phrase) if verdict.evidence_phrase else None
    evidence = _evidence(attempt, span) if span else NO_EVIDENCE

    if verdict.target_used == "no":
        return _judgement("needs_help", "not_yet", "concept_missing", evidence, model_feedback)
    if verdict.target_used == "partly":
        return _judgement("needs_help", "not_yet", "concept_partly_used", evidence, model_feedback)

    # The model says the target was used. Check that claim before believing it.
    if span is None:
        return _judgement(
            "uncertain", "unclear", "evidence_not_found", NO_EVIDENCE, copy.EVIDENCE_NOT_FOUND
        )
    quoted = attempt[span.start : span.end]
    if verdict.uses_hindi_for_target or hindi_share(quoted) >= HINDI_SHARE_LIMIT:
        return _judgement(
            "needs_help", "not_yet", "concept_partly_used", evidence, copy.still_in_hindi(pattern)
        )
    if lesson.level == "independent":
        if _inside_copied_sentence(attempt, span, accepted_sentences(lesson)):
            return _judgement(
                "needs_help",
                "not_yet",
                "repeated_model_sentence",
                evidence,
                copy.REPEATED_MODEL_SENTENCE,
            )
        if not verdict.answers_question:
            return _judgement(
                "needs_help",
                "not_yet",
                "did_not_answer_question",
                evidence,
                copy.DID_NOT_ANSWER_QUESTION,
            )
    return _judgement("success", success_kind(lesson), "concept_used", evidence, model_feedback)


def _inside_copied_sentence(attempt: str, span: Span, sentences: list[str]) -> bool:
    """Whether the evidence is just a verbatim copy of a sentence the learner was shown."""
    for sentence in sentences:
        copied = find_phrase(attempt, sentence)
        if copied is not None and copied.start <= span.start and span.end <= copied.end:
            return True
    return False


def _evidence(attempt: str, span: Span) -> Evidence:
    return Evidence(attempt_phrase=attempt[span.start : span.end][:300], span=span)


def _rules(
    outcome: PracticeOutcome,
    demonstrated: Demonstrated,
    reason: ReasonCode,
    evidence: Evidence,
    feedback: LocalizedText,
) -> Judgement:
    return Judgement(outcome, demonstrated, reason, evidence, feedback, decided_by_rules=True)


def _judgement(
    outcome: PracticeOutcome,
    demonstrated: Demonstrated,
    reason: ReasonCode,
    evidence: Evidence,
    feedback: LocalizedText,
) -> Judgement:
    return Judgement(outcome, demonstrated, reason, evidence, feedback, decided_by_rules=False)
