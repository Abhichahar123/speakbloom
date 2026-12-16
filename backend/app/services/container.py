"""Wires providers and shared limits together for the request handlers."""

from __future__ import annotations

from dataclasses import dataclass

import httpx

from app.config import Settings
from app.limits import ProviderGate, RateLimiter


@dataclass
class Services:
    settings: Settings
    rate_limiter: RateLimiter
    gate: ProviderGate


def build_services(settings: Settings, client: httpx.AsyncClient) -> Services:
    del client  # providers that need it are added in later milestones
    return Services(
        settings=settings,
        rate_limiter=RateLimiter(settings.rate_limit_per_minute),
        gate=ProviderGate(
            settings.max_concurrent_provider_calls, settings.provider_queue_timeout_seconds
        ),
    )
