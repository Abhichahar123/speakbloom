"""Assemble API responses from validated AI output and the coaching policy.

Pure functions, shared by live providers and demo fixtures, so a demo shows
exactly the validation and adaptation a live session gets.
"""

from __future__ import annotations

from typing import Any

from app.coaching.evaluation import Judgement
from app.coaching.policy import (
    active_selection,
    apply_outcome,
    history_by_skill,
    rank_improvements,
    start_lesson,
    update_skill,
)
from app.coaching.validation import validate_analysis
from app.schemas import (
    ActiveSelection,
    AnalyzeRequest,
    AnalyzeResponse,
    Comparison,
    EvaluateRequest,
    EvaluateResponse,
    Lesson,
    ResultSource,
)


def analysis_response(
    raw: Any,
    request: AnalyzeRequest,
    *,
    source: ResultSource,
    model: str | None,
    prompt_version: str,
) -> AnalyzeResponse:
    validated = validate_analysis(raw, request.transcript)
    common = {
        "source": source,
        "prompt_version": prompt_version,
        "model": model,
        "intent_summary": validated.intent_summary,
        "successes": validated.successes,
        "rejected_count": validated.rejected_count,
    }
    if validated.needs_clarification:
        return AnalyzeResponse(
            **common,
            status="needs_clarification",
            clarification=validated.clarification,
            improvements=[],
            active_improvement_ids=ActiveSelection(gentle=[], detailed=[]),
            deferred_count=0,
            lesson=None,
        )

    # Learning history is used here, by the rules, and is never sent to the model.
    ranked = rank_improvements(validated.improvements, history_by_skill(request.learning_context))
    selection = active_selection(ranked)
    active = getattr(selection, request.preferences.feedback_depth)
    return AnalyzeResponse(
        **common,
        status="ready",
        improvements=ranked,
        active_improvement_ids=selection,
        deferred_count=len(ranked) - len(active),
        lesson=start_lesson(ranked[0], request.preferences) if ranked else None,
    )


def evaluation_response(
    judgement: Judgement,
    request: EvaluateRequest,
    lesson: Lesson,
    *,
    source: ResultSource,
    model: str | None,
    prompt_version: str,
) -> EvaluateResponse:
    lesson_after, next_step = apply_outcome(lesson, judgement.outcome)
    skill_state = update_skill(
        request.skill_state, lesson_after, judgement.outcome, judgement.demonstrated
    )
    return EvaluateResponse(
        source=source,
        prompt_version=prompt_version,
        model=model,
        outcome=judgement.outcome,
        demonstrated=judgement.demonstrated,
        reason_code=judgement.reason_code,
        evidence=judgement.evidence,
        feedback=judgement.feedback,
        comparison=Comparison(
            skill_id=lesson.improvement.skill_id,
            before=lesson.improvement.source_phrase,
            after=request.attempt_transcript,
        ),
        lesson=lesson_after,
        skill_state=skill_state,
        next_step=next_step,
    )
