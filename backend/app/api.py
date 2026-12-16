"""HTTP routes. Handlers stay thin: validation, limits, then service calls."""

from __future__ import annotations

from fastapi import APIRouter, Request

from app import __version__
from app.schemas import HealthResponse, ProviderHealth
from app.services.container import Services

UPLOAD_PATHS = frozenset({"/api/transcribe"})

router = APIRouter()


def services_of(request: Request) -> Services:
    services: Services = request.app.state.services
    return services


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
            configured=settings.transcription_configured,
        ),
        analysis=ProviderHealth(
            name="gemini",
            model=settings.gemini_model,
            configured=settings.analysis_configured,
        ),
        demo_fixtures_available=(settings.demo_fixtures_dir / "scenarios.json").is_file(),
    )
