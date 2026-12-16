"""Turn untrusted model output into evidence-grounded lesson material.

Every rule here is deterministic. Items that fail a *core* check (not quoted
from the transcript, no actual change, Hindi labelled as an English error,
"English" that is not English) are rejected and counted. Problems in
*supporting* material (a hint that gives the answer away, a pattern with no gap,
chunks that don't build the sentence) are repaired with safe fallbacks, because
the teaching point itself is still sound.
"""

from __future__ import annotations

import logging
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import ValidationError

from app.coaching import copy
from app.coaching.evidence import (
    contains_hindi,
    find_phrase,
    has_devanagari,
    hindi_share,
    is_subsequence,
    looks_english,
    same_words,
    tokenize,
)
from app.errors import provider_bad_output
from app.schemas import Improvement, LocalizedText, Span, Success
from app.services.language_analysis import (
    AnalysisEnvelope,
    Clarity,
    RawImprovement,
    RawSuccess,
    RawText,
)

logger = logging.getLogger("speakbloom.validation")

MAX_IMPROVEMENTS = 6
MAX_SUCCESSES = 4
MAX_ITEMS_EXAMINED = 10
# A phrase where at least a third of the words are Hindi is not an English
# grammar or phrasing problem: it's a bridge.
HINDI_SHARE_LIMIT = 0.34

PATTERN_BLANK = "____"
FRAME_BLANK = "___"
_BLANK_RUN = re.compile(r"_{2,}")

RejectReason = Literal[
    "malformed",
    "not_in_transcript",
    "no_change",
    "hindi_labelled_as_english_issue",
    "bridge_without_hindi",
    "suggestion_not_english",
    "overlaps_earlier_item",
    "over_limit",
]


@dataclass
class ValidatedAnalysis:
    clarity: Clarity
    clarification: LocalizedText | None
    intent_summary: str | None
    successes: list[Success]
    improvements: list[Improvement]
    rejected: Counter[str] = field(default_factory=Counter)
    repaired: Counter[str] = field(default_factory=Counter)

    @property
    def needs_clarification(self) -> bool:
        return self.clarity == "unclear"

    @property
    def rejected_count(self) -> int:
        return sum(self.rejected.values())


class _Rejected(Exception):
    def __init__(self, reason: RejectReason) -> None:
        self.reason = reason


def validate_analysis(raw: Any, transcript: str) -> ValidatedAnalysis:
    try:
        envelope = AnalysisEnvelope.model_validate(raw)
    except ValidationError:
        logger.warning("analysis output failed envelope validation")
        raise provider_bad_output("Feedback") from None

    result = ValidatedAnalysis(
        clarity=envelope.transcript_clarity,
        clarification=None,
        intent_summary=_short_text(envelope.intent_summary, 600),
        successes=[],
        improvements=[],
    )

    for item in envelope.communication_successes[:MAX_ITEMS_EXAMINED]:
        try:
            success = _success(item, transcript, result.repaired)
        except _Rejected as rejected:
            result.rejected[f"success:{rejected.reason}"] += 1
            continue
        if len(result.successes) < MAX_SUCCESSES:
            result.successes.append(success)

    if result.needs_clarification:
        # Don't teach from text we can't follow; ask instead.
        result.clarification = (
            _localized(envelope.clarification_request, result.repaired) or copy.CLARIFICATION
        )
        _log(result)
        return result

    spans: list[Span] = []
    for item in envelope.improvements[:MAX_ITEMS_EXAMINED]:
        try:
            improvement = _improvement(
                item, transcript, len(result.improvements) + 1, result.repaired
            )
            if any(_overlaps(improvement.span, span) for span in spans):
                raise _Rejected("overlaps_earlier_item")
            if len(result.improvements) >= MAX_IMPROVEMENTS:
                raise _Rejected("over_limit")
        except _Rejected as rejected:
            result.rejected[rejected.reason] += 1
            continue
        spans.append(improvement.span)
        result.improvements.append(improvement)
    unexamined = len(envelope.improvements) - MAX_ITEMS_EXAMINED
    if unexamined > 0:
        result.rejected["over_limit"] += unexamined

    _log(result)
    return result


# --- items ------------------------------------------------------------------------------


def _success(item: Any, transcript: str, repaired: Counter[str]) -> Success:
    try:
        raw = RawSuccess.model_validate(item)
    except ValidationError:
        raise _Rejected("malformed") from None
    span = find_phrase(transcript, raw.source_phrase)
    if span is None:
        raise _Rejected("not_in_transcript")
    return Success(
        source_phrase=transcript[span.start : span.end],
        span=span,
        message=fix_localized(raw.message, repaired),
    )


def _improvement(item: Any, transcript: str, number: int, repaired: Counter[str]) -> Improvement:
    try:
        raw = RawImprovement.model_validate(item)
    except ValidationError:
        raise _Rejected("malformed") from None

    span = find_phrase(transcript, raw.source_phrase)
    if span is None:
        raise _Rejected("not_in_transcript")
    # Show the learner's exact words, not the model's copy of them.
    source = transcript[span.start : span.end]

    if same_words(source, raw.improved_expression):
        raise _Rejected("no_change")
    if raw.category == "language_bridge":
        if not contains_hindi(source):
            raise _Rejected("bridge_without_hindi")
    elif hindi_share(source) >= HINDI_SHARE_LIMIT:
        raise _Rejected("hindi_labelled_as_english_issue")

    english_fields = (raw.improved_expression, raw.new_context_question, raw.new_context_example)
    if not all(looks_english(value) for value in english_fields):
        raise _Rejected("suggestion_not_english")

    improved = raw.improved_expression
    alternatives = _alternatives(raw.alternative_expressions, improved)
    pattern = _pattern(raw.reusable_pattern, improved, repaired)
    chunks = _chunks(raw.pattern_chunks, improved, repaired)
    hint_frame = _hint_frame(raw.hint_frame, improved, repaired)
    hint = fix_localized(raw.hint, repaired)
    if _reveals(hint, improved):
        repaired["hint_gave_answer"] += 1
        hint = copy.HINT_WITH_FRAME if hint_frame else copy.hint_with_pattern(pattern)

    return Improvement(
        id=f"imp-{number}",
        source_phrase=source,
        span=span,
        category=raw.category,
        meaning_impact=raw.meaning_impact,
        skill_id=raw.skill_id,
        improved_expression=improved,
        alternative_expressions=alternatives,
        reusable_pattern=pattern,
        pattern_chunks=chunks,
        explanation=fix_localized(raw.explanation, repaired),
        hint=hint,
        hint_frame=hint_frame,
        new_context_question=raw.new_context_question,
        new_context_example=raw.new_context_example,
    )


# --- supporting material ----------------------------------------------------------------


def _alternatives(values: list[str], improved: str) -> list[str]:
    kept: list[str] = []
    for value in values:
        if (
            looks_english(value)
            and not same_words(value, improved)
            and not any(same_words(value, other) for other in kept)
        ):
            kept.append(value)
    return kept


def _pattern(value: str, improved: str, repaired: Counter[str]) -> str:
    pattern = _BLANK_RUN.sub(PATTERN_BLANK, value)
    fixed_words = pattern.replace(PATTERN_BLANK, " ")
    if (
        PATTERN_BLANK not in pattern
        or not looks_english(pattern)
        or not tokenize(fixed_words)
        or not is_subsequence(fixed_words, improved)
    ):
        # The improved sentence itself is still a correct model to reuse.
        repaired["pattern"] += 1
        return improved
    return pattern


def _chunks(values: list[str], improved: str, repaired: Counter[str]) -> list[str]:
    if all(looks_english(v) for v in values) and same_words(" ".join(values), improved):
        return values
    repaired["chunks"] += 1
    return split_into_chunks(improved)


def split_into_chunks(sentence: str) -> list[str]:
    """Fallback: 2-4 roughly equal word groups, keeping the learner's punctuation."""
    words = sentence.split()
    if len(words) <= 3:
        return [sentence]
    groups = 2 if len(words) <= 6 else 3 if len(words) <= 12 else 4
    size = -(-len(words) // groups)
    return [" ".join(words[i : i + size]) for i in range(0, len(words), size)]


def _hint_frame(value: str | None, improved: str, repaired: Counter[str]) -> str | None:
    if value is None:
        return None
    frame = _BLANK_RUN.sub(FRAME_BLANK, value)
    visible = frame.replace(FRAME_BLANK, " ")
    visible_words = len(tokenize(visible))
    if (
        FRAME_BLANK not in frame
        or not looks_english(frame)
        or visible_words == 0
        or visible_words >= len(tokenize(improved))
        or not is_subsequence(visible, improved)
    ):
        repaired["hint_frame"] += 1
        return None
    return frame


def _reveals(hint: LocalizedText, improved: str) -> bool:
    return any(find_phrase(t, improved) is not None for t in (hint.en, hint.hi, hint.hinglish))


def fix_localized(raw: RawText, repaired: Counter[str] | None = None) -> LocalizedText:
    hindi = raw.hi
    if not has_devanagari(hindi):
        # The model wrote Roman script where Devanagari was asked for; the
        # Hinglish version is the honest stand-in.
        if repaired is not None:
            repaired["hindi_script"] += 1
        hindi = raw.hinglish
    return LocalizedText(en=raw.en, hi=hindi, hinglish=raw.hinglish)


def _localized(value: Any, repaired: Counter[str]) -> LocalizedText | None:
    if value is None:
        return None
    try:
        return fix_localized(RawText.model_validate(value), repaired)
    except ValidationError:
        return None


def _short_text(value: Any, limit: int) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    return value.strip()[:limit]


def _overlaps(a: Span, b: Span) -> bool:
    return a.start < b.end and b.start < a.end


def _log(result: ValidatedAnalysis) -> None:
    # Counts and reason codes only; never learner text.
    logger.info(
        "analysis validated clarity=%s improvements=%d successes=%d rejected=%s repaired=%s",
        result.clarity,
        len(result.improvements),
        len(result.successes),
        dict(result.rejected),
        dict(result.repaired),
    )
