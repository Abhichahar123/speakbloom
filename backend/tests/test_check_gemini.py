"""The `python -m app.check_gemini` command, with HTTP mocked at the transport."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable

import httpx
from pydantic import SecretStr

from app.check_gemini import OTHER_MODELS, SAMPLE_ANSWER, candidates, load_settings, run_check
from tests.conftest import make_settings

KEY = "test-gemini-key-123"
V1BETA = "GEMINI_BASE_URL=https://generativelanguage.googleapis.com/v1beta"
Handler = Callable[[httpx.Request], httpx.Response]
# The reply the user's own run got from v1beta on 2026-12-17.
HIGH_DEMAND = {
    "error": {
        "code": "service_unavailable",
        "message": "gemini-3.8-flash is currently experiencing high demand, spikes in demand "
        "are usually temporary. Please try again later.",
    }
}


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


def on_v1beta(request: httpx.Request) -> bool:
    return request.url.path.startswith("/v1beta/")


def pair_count(configured: str) -> int:
    return 2 * len({configured, *OTHER_MODELS})


def test_candidates_try_each_model_on_your_version_then_the_other() -> None:
    found = candidates(make_settings(gemini_model="gemini-3.8-flash"))
    assert [c.label for c in found[:4]] == [
        "gemini-3.8-flash on v1 (your settings)",
        "gemini-3.8-flash on v1beta",
        "gemini-3.7-flash on v1",
        "gemini-3.7-flash on v1beta",
    ]
    assert len(found) == pair_count("gemini-3.8-flash")
    assert found[0].env_lines == ()
    assert found[3].env_lines == (V1BETA, "GEMINI_MODEL=gemini-3.7-flash")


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
            return httpx.Response(503, json=HIGH_DEMAND)
        return ok()

    code, output, requests = run(handler, gemini_model="gemini-3.8-flash")
    assert code == 1
    assert "HTTP 503" in output
    assert "code=service_unavailable; message=gemini-3.8-flash is currently experiencing" in output
    assert on_v1beta(requests[1])
    # gemini-3.7-flash on your own version passes, so only the model changes.
    assert "add these lines" in output
    assert "GEMINI_MODEL=gemini-3.7-flash" in output
    assert V1BETA not in output
    assert len(requests) == 2 + 4


def test_other_api_version_is_suggested_when_only_it_works() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return ok() if on_v1beta(request) else httpx.Response(503, json=HIGH_DEMAND)

    code, output, _ = run(handler)
    assert code == 1
    assert V1BETA in output
    assert "GEMINI_MODEL=" not in output


def test_default_model_falls_back_to_trying_the_larger_one() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if model_of(request) == "gemini-3.8-flash":
            return ok()
        return httpx.Response(503, json=HIGH_DEMAND)

    code, output, _ = run(handler)
    assert code == 1
    assert "gemini-3.5-flash-lite on v1 (your settings)" in output
    assert "GEMINI_MODEL=gemini-3.8-flash" in output


def test_the_users_case_v1_hangs_and_the_model_is_overloaded() -> None:
    # v1 never answers; on v1beta gemini-3.8-flash is overloaded but 3.7 works.
    def handler(request: httpx.Request) -> httpx.Response:
        if not on_v1beta(request):
            raise httpx.ReadTimeout("slow", request=request)
        if model_of(request) == "gemini-3.8-flash":
            return httpx.Response(503, json=HIGH_DEMAND)
        return ok()

    code, output, _ = run(handler, gemini_model="gemini-3.8-flash")
    assert code == 1
    assert "no answer within 25 s" in output
    assert f"   {V1BETA}\n   GEMINI_MODEL=gemini-3.7-flash" in output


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


def test_refusals_are_not_called_busy_and_the_key_is_never_printed() -> None:
    body = {"error": {"code": "permission_denied", "message": f"Key {KEY} is not allowed."}}
    code, output, requests = run(lambda _: httpx.Response(403, json=body))
    assert code == 1
    assert "Nothing passed every step" in output
    assert "Google refused at least one request" in output
    assert "busy" not in output
    assert KEY not in output
    assert "[key hidden]" in output
    # Each candidate stops at its first failed step.
    assert len(requests) == pair_count("gemini-3.5-flash-lite")


def test_busy_everywhere_says_it_is_on_googles_side() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if model_of(request) == "gemini-3.5-flash":
            return httpx.Response(502, text="<html>Bad Gateway</html>")
        if on_v1beta(request):
            return httpx.Response(503, json=HIGH_DEMAND)
        raise httpx.ReadTimeout("slow", request=request)

    code, output, _ = run(handler)
    assert code == 1
    assert "HTTP 502" in output and "Bad Gateway" in output
    assert "Every failure was Google being busy or not answering" in output


def test_a_slow_real_request_gets_the_longer_timeout() -> None:
    timeouts: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        timeouts.append(request.extensions["timeout"]["read"])
        return ok()

    assert run(handler)[0] == 0
    assert timeouts == [25.0, 60.0, 60.0, 60.0]


def test_missing_key_is_explained() -> None:
    lines: list[str] = []

    async def go() -> int:
        async with httpx.AsyncClient() as client:
            return await run_check(make_settings(), client, lines.append)

    assert asyncio.run(go()) == 1
    assert "GEMINI_API_KEY is not set" in lines[0]


def test_bad_settings_are_explained_before_anything_is_sent() -> None:
    lines: list[str] = []
    bad = "GEMINI_MODEL=gemini-3.7-flash"
    assert load_settings(lines.append, lambda: make_settings(gemini_model=bad)) is None
    output = "\n".join(lines)
    assert "nothing was sent to Google" in output
    assert "with GEMINI_MODEL= only once" in output
    assert "Value error" not in output
    assert bad not in output
