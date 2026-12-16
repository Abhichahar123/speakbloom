"""Bounded retries for transient provider failures."""

from __future__ import annotations

import asyncio
import logging
import random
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
    sleep: Sleep = asyncio.sleep,
) -> httpx.Response:
    """Call ``send`` until it returns a non-retryable response or retries run out.

    Returns the final response (which may still carry a retryable status: the
    caller decides how to describe it). Raises learner-facing errors for
    timeouts and connection failures.
    """
    for attempt in range(retries + 1):
        last_attempt = attempt == retries
        try:
            response = await send()
        except httpx.TimeoutException:
            logger.warning("%s timed out (attempt %d)", provider, attempt + 1)
            if last_attempt:
                raise provider_timeout(what) from None
            await sleep(backoff_delay(attempt, None))
            continue
        except httpx.TransportError as error:
            logger.warning(
                "%s transport error %s (attempt %d)", provider, type(error).__name__, attempt + 1
            )
            if last_attempt:
                raise provider_unavailable(what) from None
            await sleep(backoff_delay(attempt, None))
            continue

        if response.status_code in RETRYABLE_STATUS and not last_attempt:
            logger.warning(
                "%s returned %d (attempt %d), retrying", provider, response.status_code, attempt + 1
            )
            await sleep(backoff_delay(attempt, response))
            continue
        return response

    raise AssertionError("unreachable")  # pragma: no cover
