"""The `python -m app.check_gemini` command, with HTTP mocked at the transport."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable

import httpx
from pydantic import SecretStr

from app.check_gemini import SAMPLE_ANSWER, run_check
from tests.conftest import make_settings

KEY = "test-gemini-key-123"
Handler = Callable[[httpx.Request], httpx.Response]


def ok(text: str = "OK") -> httpx.Response:
    steps = [{"type": "model_output", "content": [{"type": "text", "text": text}]}]
    return httpx.Response(200, json={"status": "completed", "steps": steps})


def run(handler: Handler, **overrides: object) -> tuple[int, str, list[httpx.Request]]:
    requests: list[httpx.Request] = []

    def record(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return handler(request)

    lines: list[str] = []
    settings = make_settings(gemini_api_key=SecretStr(KEY), **overrides)

    async def go() -> int:
        async with httpx.AsyncClient(transport=httpx.MockTransport(record)) as client:
            return await run_check(settings, client, lines.append)

    code = asyncio.run(go())
    return code, "\n".join(lines), requests


def model_of(request: httpx.Request) -> str:
    return str(json.loads(request.content)["model"])


def test_all_steps_pass_with_the_current_settings() -> None:
    code, output, requests = run(lambda _: ok())
    assert code == 0
    assert "works with your settings" in output
    assert len(requests) == 4
    real = json.loads(requests[-1].content)
    assert real["store"] is False
    assert real["response_format"]["mime_type"] == "application/json"
    assert "belong" in real["input"]  # the fixed sample answer, nothing else
    assert "I am belong to Delhi" in SAMPLE_ANSWER
    assert all(r.headers["x-goog-api-key"] == KEY for r in requests)


def test_failure_prints_googles_code_and_message_and_tries_alternatives() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if model_of(request) == "gemini-3.8-flash":
            body = {"error": {"code": "unavailable", "message": "The model is overloaded."}}
            return httpx.Response(503, json=body)
        return ok()

    code, output, requests = run(handler, gemini_model="gemini-3.8-flash")
    assert code == 1
    assert "HTTP 503" in output
    assert "code=unavailable; message=The model is overloaded." in output
    # Same model on v1beta fails too, then the next model passes all four steps.
    assert "/v1beta/interactions" in str(requests[1].url)
    assert "GEMINI_MODEL=gemini-3.7-flash" in output
    assert len(requests) == 2 + 4


def test_the_list_wrapped_body_seen_from_the_live_endpoint_is_read() -> None:
    body = [
        {
            "error": {
                "code": 403,
                "message": "Permission denied on the service.",
                "status": "PERMISSION_DENIED",
            }
        }
    ]
    _, output, _ = run(lambda _: httpx.Response(403, json=body))
    assert "code=PERMISSION_DENIED; message=Permission denied on the service." in output


def test_other_api_version_is_suggested_when_only_it_works() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.startswith("/v1beta/"):
            return ok()
        return httpx.Response(503, json={"error": {"code": "unavailable", "message": "x"}})

    code, output, _ = run(handler)
    assert code == 1
    assert "GEMINI_BASE_URL=https://generativelanguage.googleapis.com/v1beta" in output


def test_nothing_working_says_so_and_never_prints_the_key() -> None:
    body = {"error": {"code": "permission_denied", "message": f"Key {KEY} is not allowed."}}
    code, output, requests = run(lambda _: httpx.Response(403, json=body))
    assert code == 1
    assert "Nothing passed every step" in output
    assert KEY not in output
    assert "[key hidden]" in output
    assert len(requests) == 4  # each candidate stops at its first failed step


def test_timeouts_and_unreadable_bodies_are_reported() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if model_of(request) == "gemini-3.5-flash":
            return httpx.Response(502, text="<html>Bad Gateway</html>")
        raise httpx.ReadTimeout("slow", request=request)

    code, output, _ = run(handler)
    assert code == 1
    assert "no answer within 60 s" in output
    assert "HTTP 502" in output and "Bad Gateway" in output


def test_missing_key_is_explained() -> None:
    lines: list[str] = []

    async def go() -> int:
        async with httpx.AsyncClient() as client:
            return await run_check(make_settings(), client, lines.append)

    assert asyncio.run(go()) == 1
    assert "GEMINI_API_KEY is not set" in lines[0]
