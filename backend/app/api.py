"""HTTP routes. Handlers stay thin: validation, limits, then service calls."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, File, Request, UploadFile

from app import __version__
from app.errors import AppError, provider_not_configured
from app.limits import client_key
from app.schemas import HealthResponse, ProviderHealth, TranscribeResponse
from app.services.audio import validate_audio
from app.services.container import Services

UPLOAD_PATHS = frozenset({"/api/transcribe"})

router = APIRouter()


def services_of(request: Request) -> Services:
    services: Services = request.app.state.services
    return services


def enforce_rate_limit(request: Request, services: Services) -> None:
    services.rate_limiter.check(client_key(request, services.settings.trust_proxy_headers))


@router.get("/health", response_model=HealthResponse)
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
        demo_fixtures_available=(settings.demo_fixtures_dir / "scenarios.json").is_file(),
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
