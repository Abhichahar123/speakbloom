"""HTTP routes. Handlers stay thin: validation, limits, then service calls."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, File, Request, UploadFile

from app import __version__
from app.coaching.evaluation import RULES_VERSION, judge, rule_judgement
from app.coaching.flow import analysis_response, evaluation_response
from app.coaching.policy import apply_learner_request, refresh, start_lesson
from app.errors import AppError, provider_not_configured
from app.limits import client_key
from app.prompts import ANALYSIS_PROMPT_VERSION, EVALUATION_PROMPT_VERSION
from app.schemas import (
    AdjustRequest,
    AdjustResponse,
    AnalyzeRequest,
    AnalyzeResponse,
    DemoScenariosResponse,
    EvaluateRequest,
    EvaluateResponse,
    HealthResponse,
    LessonRequest,
    LessonResponse,
    ProviderHealth,
    TranscribeResponse,
)
from app.services.audio import validate_audio
from app.services.container import Services
from app.services.demo_fixtures import DEMO_PROMPT_VERSION, DemoFixtures

UPLOAD_PATHS = frozenset({"/api/transcribe"})

router = APIRouter()


def services_of(request: Request) -> Services:
    services: Services = request.app.state.services
    return services


def enforce_rate_limit(request: Request, services: Services) -> None:
    services.rate_limiter.check(client_key(request, services.settings.trust_proxy_headers))


# /health is for the host's and Docker's health checks. The website asks /api/status instead: the
# EasyPrivacy list, on by default in uBlock Origin, blocks browser requests to onrender.com/health.
@router.get("/health", response_model=HealthResponse)
@router.get("/api/status", response_model=HealthResponse)
async def health(request: Request) -> HealthResponse:
    services = services_of(request)
    settings = services.settings
    return HealthResponse(
        status="ok",
        version=__version__,
        transcription=ProviderHealth(
            name="sarvam",
            model=settings.sarvam_stt_model,
            configured=services.transcriber is not None,
        ),
        analysis=ProviderHealth(
            name="gemini",
            model=settings.gemini_model,
            configured=settings.analysis_configured,
        ),
        demo_fixtures_available=services.demo is not None,
    )


@router.post("/api/transcribe", response_model=TranscribeResponse)
async def transcribe(request: Request, audio: Annotated[UploadFile, File()]) -> TranscribeResponse:
    services = services_of(request)
    enforce_rate_limit(request, services)
    if services.transcriber is None:
        raise provider_not_configured("Speech recognition")

    settings = services.settings
    validated = await validate_audio(
        audio, max_bytes=settings.max_upload_bytes, max_seconds=settings.max_audio_seconds
    )
    async with services.gate.slot():
        result = await services.transcriber.transcribe(validated)

    if not result.transcript:
        raise AppError(
            "no_speech_detected",
            "We couldn't hear any words in that recording. Try speaking a little closer to "
            "the microphone, or type your answer instead.",
            status_code=422,
        )
    return TranscribeResponse(
        source="live",
        provider=result.provider,
        model=result.model,
        mode=result.mode,
        transcript=result.transcript,
        language_code=result.language_code,
        duration_seconds=(
            round(validated.duration_seconds, 2) if validated.duration_seconds is not None else None
        ),
    )


def demo_of(services: Services) -> DemoFixtures:
    if services.demo is None:
        raise AppError(
            "not_found", "Demo journeys aren't available on this server.", status_code=404
        )
    return services.demo


@router.get("/api/demo/scenarios", response_model=DemoScenariosResponse)
async def demo_scenarios(request: Request) -> DemoScenariosResponse:
    return DemoScenariosResponse(
        source="demo_fixture", scenarios=demo_of(services_of(request)).scenarios
    )


@router.post("/api/analyze", response_model=AnalyzeResponse)
async def analyze(request: Request, body: AnalyzeRequest) -> AnalyzeResponse:
    services = services_of(request)
    enforce_rate_limit(request, services)
    if body.demo_fixture_id is not None:
        raw = demo_of(services).analysis_output(body.demo_fixture_id, body.transcript)
        # A scripted journey must not depend on the visitor's saved history.
        scripted = body.model_copy(update={"learning_context": []})
        return analysis_response(
            raw, scripted, source="demo_fixture", model=None, prompt_version=DEMO_PROMPT_VERSION
        )
    analyzer = services.analyzer
    if analyzer is None:
        raise provider_not_configured("Feedback")
    async with services.gate.slot():
        raw = await analyzer.analyze(question=body.question, transcript=body.transcript)
    return analysis_response(
        raw, body, source="live", model=analyzer.model, prompt_version=ANALYSIS_PROMPT_VERSION
    )


@router.post("/api/evaluate", response_model=EvaluateResponse)
async def evaluate(request: Request, body: EvaluateRequest) -> EvaluateResponse:
    services = services_of(request)
    enforce_rate_limit(request, services)
    lesson = refresh(body.lesson)
    if lesson.status != "active":
        raise AppError(
            "validation_error",
            "This practice has already finished. Start a new one.",
            status_code=409,
        )
    if body.skill_state is not None and body.skill_state.skill_id != lesson.improvement.skill_id:
        raise AppError(
            "validation_error", "The learning history is for a different skill.", status_code=422
        )
    attempt = body.attempt_transcript
    if body.demo_fixture_id is not None:
        raw = demo_of(services).evaluation_output(
            body.demo_fixture_id, lesson.improvement.skill_id, attempt
        )
        # Same order as live: rules first, the stand-in model output only if they don't decide.
        decided = rule_judgement(lesson, attempt)
        return evaluation_response(
            decided or judge(raw, lesson, attempt),
            body,
            lesson,
            source="demo_fixture",
            model=None,
            prompt_version=RULES_VERSION if decided else DEMO_PROMPT_VERSION,
        )

    decided = rule_judgement(lesson, attempt)
    if decided is not None:
        return evaluation_response(
            decided, body, lesson, source="live", model=None, prompt_version=RULES_VERSION
        )

    evaluator = services.evaluator
    if evaluator is None:
        raise provider_not_configured("Checking your answer")
    async with services.gate.slot():
        live = await evaluator.evaluate(lesson=lesson, attempt=attempt)
    return evaluation_response(
        judge(live, lesson, attempt),
        body,
        lesson,
        source="live",
        model=evaluator.model,
        prompt_version=EVALUATION_PROMPT_VERSION,
    )


@router.post("/api/coach/lesson", response_model=LessonResponse)
async def coach_lesson(body: LessonRequest) -> LessonResponse:
    """Start a lesson on another improvement. Rules only: no AI call."""
    return LessonResponse(lesson=start_lesson(body.improvement, body.preferences))


@router.post("/api/coach/adjust", response_model=AdjustResponse)
async def coach_adjust(body: AdjustRequest) -> AdjustResponse:
    """Apply a learner control (hint, easier, another example, challenge). Rules only."""
    lesson, applied = apply_learner_request(refresh(body.lesson), body.request)
    return AdjustResponse(lesson=lesson, applied=applied)
