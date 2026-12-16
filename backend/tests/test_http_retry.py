"""Bounded retries: never retry past the time budget the browser is waiting for."""

from __future__ import annotations

import asyncio

import httpx
import pytest

from app.errors import AppError
from app.services.http_retry import send_with_retries


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.now += seconds


def run(
    send, clock: FakeClock, *, retries: int = 2, attempt_timeout: float = 10, budget: float = 55
):  # type: ignore[no-untyped-def]
    return asyncio.run(
        send_with_retries(
            send,
            retries=retries,
            what="Test",
            provider="test",
            attempt_timeout=attempt_timeout,
            budget_seconds=budget,
            sleep=clock.sleep,
            clock=clock,
        )
    )


def test_fast_transient_failures_are_retried() -> None:
    clock = FakeClock()
    responses = [httpx.Response(503), httpx.Response(429), httpx.Response(200)]

    async def send() -> httpx.Response:
        clock.now += 1
        return responses.pop(0)

    assert run(send, clock).status_code == 200


def test_a_slow_timeout_is_not_retried_past_the_budget() -> None:
    clock = FakeClock()
    calls = 0

    async def send() -> httpx.Response:
        nonlocal calls
        calls += 1
        clock.now += 30  # each attempt runs to its timeout
        raise httpx.ReadTimeout("slow")

    with pytest.raises(AppError) as caught:
        run(send, clock, attempt_timeout=30, budget=55)
    assert caught.value.code == "provider_timeout"
    assert calls == 1  # 30 s used; another 30 s attempt would end past 55 s
    assert clock.now <= 55


def test_retries_stop_when_the_budget_runs_out_and_the_last_response_is_returned() -> None:
    clock = FakeClock()
    calls = 0

    async def send() -> httpx.Response:
        nonlocal calls
        calls += 1
        clock.now += 20
        return httpx.Response(502)

    response = run(send, clock, retries=5, attempt_timeout=20, budget=55)
    assert response.status_code == 502
    assert calls == 2
    assert clock.now <= 55


def test_non_retryable_status_returns_immediately() -> None:
    clock = FakeClock()
    calls = 0

    async def send() -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(400)

    assert run(send, clock).status_code == 400
    assert calls == 1
