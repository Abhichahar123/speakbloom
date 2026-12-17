"""Health, configuration, error shape and request-limit behaviour."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError

from app.errors import AppError, install_error_handlers
from app.limits import BodySizeLimitMiddleware, ProviderGate, RateLimiter
from app.main import create_app
from tests.conftest import make_services, make_settings


def test_health_reports_providers_without_secrets() -> None:
    settings = make_settings(sarvam_api_key=SecretStr("sk-very-secret"))
    # Real service wiring (no injected fakes): the key builds a Sarvam transcriber.
    with TestClient(create_app(settings)) as client:
        response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["transcription"] == {"name": "sarvam", "model": "saaras:v4", "configured": True}
    assert body["analysis"]["configured"] is False
    assert "sk-very-secret" not in response.text


def test_status_gives_the_same_answer_as_health() -> None:
    # The website asks /api/status: ad blockers block browser requests to onrender.com/health.
    settings = make_settings(sarvam_api_key=SecretStr("sk-very-secret"))
    with TestClient(create_app(settings, make_services(settings))) as client:
        health = client.get("/health")
        status = client.get("/api/status")
    assert status.status_code == 200
    assert status.json() == health.json()
    assert "sk-very-secret" not in status.text


def test_page_is_revalidated_on_every_visit_but_hashed_assets_are_not(tmp_path: Path) -> None:
    # A page served from the browser's cache would skip the request that wakes a sleeping host.
    (tmp_path / "index.html").write_text("<!doctype html><title>SpeakBloom</title>")
    (tmp_path / "favicon.svg").write_text("<svg/>")
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "index-abc123.js").write_text("console.log(1)")
    settings = make_settings(frontend_dist_dir=tmp_path)
    with TestClient(create_app(settings, make_services(settings))) as client:
        page = client.get("/")
        icon = client.get("/favicon.svg")
        script = client.get("/assets/index-abc123.js")
        revalidated = client.get("/", headers={"If-None-Match": page.headers["etag"]})
    assert page.status_code == 200
    assert "SpeakBloom" in page.text
    assert page.headers["cache-control"] == "no-cache"
    assert icon.headers["cache-control"] == "no-cache"
    assert script.status_code == 200
    assert "cache-control" not in script.headers
    assert revalidated.status_code == 304
    assert revalidated.headers["cache-control"] == "no-cache"


def test_blank_keys_count_as_missing_and_origins_split() -> None:
    settings = make_settings(
        gemini_api_key="  ", cors_allowed_origins="https://a.example, https://b.example"
    )
    assert settings.gemini_api_key is None
    assert settings.analysis_configured is False
    assert settings.cors_allowed_origins == ["https://a.example", "https://b.example"]


@pytest.mark.parametrize(
    ("value", "hint"),
    [
        # The shape of the first live setup's mistake: the whole line pasted as the value.
        ("GEMINI_MODEL=gemini-3.7-flash", "only once"),
        ("Gemini 3.5 Flash", "model name from Google's list"),
        ("Pasted-Secret-Value-123", "model name from Google's list"),
    ],
)
def test_a_malformed_model_name_stops_startup_without_echoing_it(value: str, hint: str) -> None:
    with pytest.raises(ValidationError) as caught:
        make_settings(gemini_model=value)
    message = str(caught.value)
    assert hint in message
    assert value not in message
    assert "input_value" not in message


def test_model_name_whitespace_is_trimmed() -> None:
    assert make_settings(gemini_model="  gemini-3.5-flash-lite ").gemini_model == (
        "gemini-3.5-flash-lite"
    )


def test_unknown_route_uses_standard_error_shape(client: TestClient) -> None:
    response = client.get("/api/nope")
    assert response.status_code == 404
    assert response.json() == {
        "error": {"code": "not_found", "message": "Not found.", "retryable": False}
    }


def test_cors_allows_only_configured_origins() -> None:
    settings = make_settings(cors_allowed_origins="https://app.example")
    with TestClient(create_app(settings, make_services(settings))) as client:
        allowed = client.get("/health", headers={"Origin": "https://app.example"})
        denied = client.get("/health", headers={"Origin": "https://evil.example"})
    assert allowed.headers.get("access-control-allow-origin") == "https://app.example"
    assert "access-control-allow-origin" not in denied.headers


def _echo_app(limit: int) -> FastAPI:
    app = FastAPI()
    install_error_handlers(app)

    @app.post("/echo")
    async def echo(payload: dict[str, str]) -> dict[str, int]:
        return {"size": len(payload.get("text", ""))}

    app.add_middleware(
        BodySizeLimitMiddleware,
        default_limit=limit,
        upload_limit=limit * 10,
        upload_paths=frozenset({"/upload"}),
    )
    return app


def test_body_limit_rejects_declared_and_streamed_oversize() -> None:
    client = TestClient(_echo_app(limit=200))
    assert client.post("/echo", json={"text": "x" * 50}).status_code == 200

    too_big = client.post("/echo", json={"text": "x" * 500})
    assert too_big.status_code == 413
    assert too_big.json()["error"]["code"] == "payload_too_large"

    # No Content-Length header: the middleware must still count streamed bytes.
    def chunks():  # type: ignore[no-untyped-def]
        yield b'{"text": "'
        for _ in range(10):
            yield b"x" * 50
        yield b'"}'

    streamed = client.post("/echo", content=chunks(), headers={"content-type": "application/json"})
    assert streamed.status_code == 413


def test_rate_limiter_window_and_reset() -> None:
    limiter = RateLimiter(per_minute=2)
    limiter.check("a", now=0.0)
    limiter.check("a", now=1.0)
    with pytest.raises(AppError) as exc:
        limiter.check("a", now=2.0)
    assert exc.value.code == "rate_limited" and exc.value.status_code == 429
    limiter.check("b", now=2.0)  # other clients unaffected
    limiter.check("a", now=61.5)  # window has slid past the first hit


def test_rate_limiter_bounds_tracked_clients() -> None:
    limiter = RateLimiter(per_minute=5, max_clients=3)
    for key in "abcde":
        limiter.check(key, now=0.0)
    assert len(limiter._hits) == 3


def test_provider_gate_times_out_when_saturated() -> None:
    async def scenario() -> str:
        gate = ProviderGate(max_concurrent=1, queue_timeout_seconds=0.01)
        async with gate.slot():
            try:
                async with gate.slot():
                    return "entered"
            except AppError as error:
                return error.code

    assert asyncio.run(scenario()) == "server_busy"
