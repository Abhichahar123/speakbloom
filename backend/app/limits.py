"""Public-request protections: body size, per-client rate limit, provider concurrency.

All in-process. A single-instance prototype doesn't need Redis; if this ever runs
as several replicas, the rate limit becomes per-replica and that's acceptable for
a prototype (documented in the README).
"""

from __future__ import annotations

import asyncio
import json
import time
from collections import OrderedDict, deque
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Request
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.errors import AppError, error_body


class BodySizeLimitMiddleware:
    """Rejects request bodies over a per-path byte limit before the app sees them.

    The body is buffered up to the limit and replayed to the app. Counting the
    received bytes (rather than trusting Content-Length) also covers chunked
    uploads. Buffering is fine at these sizes: JSON bodies are capped at a few
    hundred KB and audio is read into memory for validation anyway.
    """

    def __init__(
        self, app: ASGIApp, *, default_limit: int, upload_limit: int, upload_paths: frozenset[str]
    ) -> None:
        self.app = app
        self.default_limit = default_limit
        self.upload_limit = upload_limit
        self.upload_paths = upload_paths

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] in ("GET", "HEAD", "OPTIONS"):
            await self.app(scope, receive, send)
            return

        limit = self.upload_limit if scope["path"] in self.upload_paths else self.default_limit
        declared = _content_length(scope)
        if declared is not None and declared > limit:
            await _send_too_large(send)
            return

        parts: list[bytes] = []
        received = 0
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            chunk = message.get("body", b"")
            received += len(chunk)
            if received > limit:
                await _send_too_large(send)
                return
            parts.append(chunk)
            if not message.get("more_body", False):
                break

        body = b"".join(parts)
        replayed = False

        async def replay() -> Message:
            nonlocal replayed
            if not replayed:
                replayed = True
                return {"type": "http.request", "body": body, "more_body": False}
            return await receive()

        await self.app(scope, replay, send)


def _content_length(scope: Scope) -> int | None:
    for name, value in scope.get("headers", []):
        if name == b"content-length":
            try:
                return int(value)
            except ValueError:
                return None
    return None


async def _send_too_large(send: Send) -> None:
    body = json.dumps(
        error_body(
            "payload_too_large",
            "That upload is too large. Please keep recordings under 30 seconds.",
            False,
        )
    ).encode()
    await send(
        {
            "type": "http.response.start",
            "status": 413,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode()),
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})


class RateLimiter:
    """Sliding-window limit per client key, with a bounded number of tracked clients."""

    def __init__(self, per_minute: int, *, max_clients: int = 10_000) -> None:
        self.per_minute = per_minute
        self.max_clients = max_clients
        self._hits: OrderedDict[str, deque[float]] = OrderedDict()

    def check(self, key: str, now: float | None = None) -> None:
        now = time.monotonic() if now is None else now
        window_start = now - 60.0
        hits = self._hits.pop(key, None) or deque()
        while hits and hits[0] <= window_start:
            hits.popleft()
        if len(hits) >= self.per_minute:
            self._hits[key] = hits
            raise AppError(
                "rate_limited",
                "You're going a little fast. Please wait a moment and try again.",
                status_code=429,
                retryable=True,
            )
        hits.append(now)
        self._hits[key] = hits  # re-insert as most recent
        while len(self._hits) > self.max_clients:
            self._hits.popitem(last=False)


def client_key(request: Request, trust_proxy_headers: bool) -> str:
    if trust_proxy_headers:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


class ProviderGate:
    """Caps concurrent calls to external AI providers across all requests."""

    def __init__(self, max_concurrent: int, queue_timeout_seconds: float) -> None:
        self._semaphore = asyncio.Semaphore(max_concurrent)
        self._queue_timeout = queue_timeout_seconds

    @asynccontextmanager
    async def slot(self) -> AsyncIterator[None]:
        try:
            await asyncio.wait_for(self._semaphore.acquire(), timeout=self._queue_timeout)
        except TimeoutError:
            raise AppError(
                "server_busy",
                "Lots of learners are practising right now. Please try again in a moment.",
                status_code=503,
                retryable=True,
            ) from None
        try:
            yield
        finally:
            self._semaphore.release()
