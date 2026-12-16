"""Wires providers and shared limits together for the request handlers."""

from __future__ import annotations

from dataclasses import dataclass

import httpx

from app.config import Settings
from app.limits import ProviderGate, RateLimiter
from app.services.demo_fixtures import DemoFixtures, try_load_demo_fixtures
from app.services.gemini import GeminiClient
from app.services.language_analysis import AnalysisProvider, GeminiLanguageAnalyzer
from app.services.practice_evaluation import EvaluationProvider, GeminiPracticeEvaluator
from app.services.transcription import SarvamTranscriber, Transcriber


@dataclass
class Services:
    settings: Settings
    rate_limiter: RateLimiter
    gate: ProviderGate
    transcriber: Transcriber | None = None
    analyzer: AnalysisProvider | None = None
    evaluator: EvaluationProvider | None = None
    demo: DemoFixtures | None = None


def build_services(settings: Settings, client: httpx.AsyncClient) -> Services:
    gemini = GeminiClient(client, settings) if settings.analysis_configured else None
    return Services(
        settings=settings,
        rate_limiter=RateLimiter(settings.rate_limit_per_minute),
        gate=ProviderGate(
            settings.max_concurrent_provider_calls, settings.provider_queue_timeout_seconds
        ),
        transcriber=(
            SarvamTranscriber(client, settings) if settings.transcription_configured else None
        ),
        analyzer=GeminiLanguageAnalyzer(gemini) if gemini else None,
        evaluator=GeminiPracticeEvaluator(gemini) if gemini else None,
        demo=try_load_demo_fixtures(settings.demo_fixtures_dir),
    )
