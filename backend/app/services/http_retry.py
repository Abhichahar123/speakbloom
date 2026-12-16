"""Bounded retries for transient provider failures."""

from __future__ import annotations

import asyncio
import logging
import random
import time
from collections.abc import Awaitable, Callable

import httpx

from app.errors import provider_timeout, provider_unavailable

logger = logging.getLogger("speakbloom.http")

# Retrying a 4xx other than 429 never helps (bad request, auth, no credits).
RETRYABLE_STATUS = frozenset({429, 500, 502, 503, 504})
MAX_RETRY_AFTER_SECONDS = 4.0

Sleep = Callable[[float], Awaitable[None]]


def backoff_delay(attempt: int, response: httpx.Response | None) -> float:
    if response is not None:
        retry_after = response.headers.get("retry-after")
        if retry_after:
            try:
                return min(float(retry_after), MAX_RETRY_AFTER_SECONDS)
            except ValueError:
                pass
    return min(0.5 * (2**attempt) + random.uniform(0, 0.25), MAX_RETRY_AFTER_SECONDS)


async def send_with_retries(
    send: Callable[[], Awaitable[httpx.Response]],
    *,
    retries: int,
    what: str,
    provider: str,
    attempt_timeout: float,
    budget_seconds: float,
    sleep: Sleep = asyncio.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> httpx.Response:
    """Call ``send`` until it returns a non-retryable response or retries run out.

    A retry is only started if waiting for it and letting it run to
    ``attempt_timeout`` still fits in ``budget_seconds`` from the first call, so
    the caller gets an answer (or a clear error) before the browser gives up.

    Returns the final response (which may still carry a retryable status: the
    caller decides how to describe it). Raises learner-facing errors for
    timeouts and connection failures.
    """
    started = clock()

    def can_retry(attempt: int, delay: float) -> bool:
        if attempt >= retries:
            return False
        return clock() - started + delay + attempt_timeout <= budget_seconds

    for attempt in range(retries + 1):
        try:
            response = await send()
        except httpx.TimeoutException:
            logger.warning("%s timed out (attempt %d)", provider, attempt + 1)
            delay = backoff_delay(attempt, None)
            if not can_retry(attempt, delay):
                raise provider_timeout(what) from None
            await sleep(delay)
            continue
        except httpx.TransportError as error:
            logger.warning(
                "%s transport error %s (attempt %d)", provider, type(error).__name__, attempt + 1
            )
            delay = backoff_delay(attempt, None)
            if not can_retry(attempt, delay):
                raise provider_unavailable(what) from None
            await sleep(delay)
            continue

        if response.status_code in RETRYABLE_STATUS:
            delay = backoff_delay(attempt, response)
            if can_retry(attempt, delay):
                logger.warning(
                    "%s returned %d (attempt %d), retrying",
                    provider,
                    response.status_code,
                    attempt + 1,
                )
                await sleep(delay)
                continue
        return response

    raise AssertionError("unreachable")  # pragma: no cover
