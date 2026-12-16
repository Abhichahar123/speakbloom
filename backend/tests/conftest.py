from __future__ import annotations

import os
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.limits import ProviderGate, RateLimiter
from app.main import create_app
from app.services.container import Services


@pytest.fixture(autouse=True)
def _isolate_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Tests must never pick up real keys or settings from the developer's shell."""
    for name in list(os.environ):
        if name.startswith(("SARVAM_", "GEMINI_")) or name in {
            "CORS_ALLOWED_ORIGINS",
            "RATE_LIMIT_PER_MINUTE",
            "FRONTEND_DIST_DIR",
        }:
            monkeypatch.delenv(name, raising=False)


def make_settings(**overrides: Any) -> Settings:
    return Settings(_env_file=None, **overrides)  # type: ignore[call-arg]


def make_services(settings: Settings, **providers: Any) -> Services:
    return Services(
        settings=settings,
        rate_limiter=RateLimiter(settings.rate_limit_per_minute),
        gate=ProviderGate(
            settings.max_concurrent_provider_calls, settings.provider_queue_timeout_seconds
        ),
        **providers,
    )


@pytest.fixture
def settings() -> Settings:
    return make_settings()


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    app = create_app(settings, make_services(settings))
    with TestClient(app) as test_client:
        yield test_client
