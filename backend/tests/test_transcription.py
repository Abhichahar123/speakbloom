"""Sarvam adapter and /api/transcribe, with the provider mocked at the HTTP layer."""

from __future__ import annotations

import asyncio
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.errors import AppError
from app.main import create_app
from app.services.audio import MP4, OGG, ValidatedAudio
from app.services.transcription import SarvamTranscriber
from tests.conftest import make_services, make_settings

Handler = Callable[[httpx.Request], httpx.Response]


async def _no_sleep(_: float) -> None:
    return None


def transcriber(handler: Handler, **overrides: object) -> SarvamTranscriber:
    settings = make_settings(sarvam_api_key=SecretStr("test-key"), **overrides)
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return SarvamTranscriber(client, settings, sleep=_no_sleep)


def run(stt: SarvamTranscriber, audio: ValidatedAudio | None = None):  # type: ignore[no-untyped-def]
    audio = audio or ValidatedAudio(data=b"OggS-data", format=OGG, duration_seconds=4.2)
    return asyncio.run(stt.transcribe(audio))


def sarvam_error(status: int, code: str, message: str) -> httpx.Response:
    return httpx.Response(
        status, json={"error": {"code": code, "message": message, "request_id": "r1"}}
    )


def test_sends_documented_request_and_preserves_transcript_verbatim() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(
            200,
            json={
                "request_id": "r1",
                "transcript": " मेरा नाम Priya है। I am belong to Delhi. ",
                "language_code": "hi-IN",
                "language_probability": 0.98,
            },
        )

    result = run(transcriber(handler), ValidatedAudio(b"\0\0\0 ftypM4A ", MP4, 3.0))
    request = seen[0]
    body = request.content.decode("utf-8", errors="replace")
    assert request.url == "https://api.sarvam.ai/speech-to-text"
    assert request.headers["api-subscription-key"] == "test-key"
    assert 'name="model"\r\n\r\nsaaras:v4' in body
    assert 'name="mode"\r\n\r\ncodemix' in body
    assert 'name="language_code"\r\n\r\nunknown' in body
    assert 'filename="recording.m4a"' in body and "Content-Type: audio/mp4" in body
    # The learner's mistake and code-switching are passed through untouched.
    assert result.transcript == "मेरा नाम Priya है। I am belong to Delhi."
    assert result.language_code == "hi-IN"


def test_retries_transient_failures_then_succeeds() -> None:
    calls = 0

    def handler(_: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls < 3:
            return sarvam_error(503, "model_overloaded", "busy")
        return httpx.Response(200, json={"transcript": "hello", "language_code": "en-IN"})

    assert run(transcriber(handler)).transcript == "hello"
    assert calls == 3


def test_gives_up_after_bounded_retries() -> None:
    calls = 0

    def handler(_: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return sarvam_error(503, "model_overloaded", "busy")

    with pytest.raises(AppError) as exc:
        run(transcriber(handler, provider_max_retries=2))
    assert calls == 3
    assert exc.value.code == "provider_unavailable" and exc.value.retryable


def test_timeouts_become_retryable_504() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    with pytest.raises(AppError) as exc:
        run(transcriber(handler))
    assert (exc.value.code, exc.value.status_code, exc.value.retryable) == (
        "provider_timeout",
        504,
        True,
    )


@pytest.mark.parametrize(
    ("response", "code", "retryable"),
    [
        (
            sarvam_error(
                400,
                "invalid_request_error",
                "Audio duration exceeds the maximum limit of 30 seconds.",
            ),
            "audio_too_long",
            False,
        ),
        (
            sarvam_error(
                400,
                "invalid_request_error",
                "Failed to read the file, please check the audio format.",
            ),
            "audio_unreadable",
            False,
        ),
        (sarvam_error(403, "invalid_api_key_error", "bad key"), "provider_unavailable", False),
        (
            sarvam_error(402, "insufficient_quota_error", "No credits available."),
            "provider_unavailable",
            False,
        ),
        (httpx.Response(200, text="<html>not json</html>"), "provider_bad_output", True),
        (httpx.Response(200, json={"request_id": "r1"}), "provider_bad_output", True),
    ],
)
def test_maps_provider_failures_to_friendly_errors(
    response: httpx.Response, code: str, retryable: bool
) -> None:
    calls = 0

    def handler(_: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return response

    with pytest.raises(AppError) as exc:
        run(transcriber(handler))
    assert exc.value.code == code
    assert exc.value.retryable is retryable
    assert calls == 1  # non-transient errors are never retried
    assert "bad key" not in exc.value.message and "credits" not in exc.value.message


# --- Route level ------------------------------------------------------------------------


class FakeTranscriber:
    def __init__(self, transcript: str) -> None:
        self.transcript = transcript
        self.calls = 0

    async def transcribe(self, audio: ValidatedAudio):  # type: ignore[no-untyped-def]
        from app.services.transcription import TranscriptionResult

        self.calls += 1
        return TranscriptionResult("sarvam", "saaras:v4", "codemix", self.transcript, "en-IN")


def route_client(transcriber_impl: object | None, **overrides: object) -> TestClient:
    settings = make_settings(**overrides)
    services = make_services(settings, transcriber=transcriber_impl)
    return TestClient(create_app(settings, services))


@pytest.fixture
def wav_bytes(tmp_path: Path) -> bytes:
    if shutil.which("ffmpeg") is None:
        pytest.skip("ffmpeg not installed")
    out = tmp_path / "a.wav"
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=330:sample_rate=16000",
            "-t",
            "1.5",
            str(out),
        ],
        check=True,
    )
    return out.read_bytes()


def test_route_returns_transcript_and_measured_duration(wav_bytes: bytes) -> None:
    fake = FakeTranscriber("I am belong to Delhi.")
    with route_client(fake) as client:
        response = client.post(
            "/api/transcribe", files={"audio": ("clip.wav", wav_bytes, "audio/wav")}
        )
    assert response.status_code == 200
    body = response.json()
    assert body["source"] == "live"
    assert body["transcript"] == "I am belong to Delhi."
    assert body["duration_seconds"] == pytest.approx(1.5, abs=0.1)
    assert "confidence" not in body  # nothing invented


def test_route_reports_silence_as_no_speech(wav_bytes: bytes) -> None:
    with route_client(FakeTranscriber("")) as client:
        response = client.post(
            "/api/transcribe", files={"audio": ("clip.wav", wav_bytes, "audio/wav")}
        )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "no_speech_detected"


def test_route_without_credentials_is_a_clear_503_not_a_crash(wav_bytes: bytes) -> None:
    with route_client(None) as client:
        health = client.get("/health").json()
        response = client.post(
            "/api/transcribe", files={"audio": ("clip.wav", wav_bytes, "audio/wav")}
        )
    assert health["transcription"]["configured"] is False
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "provider_not_configured"


def test_route_rejects_bad_uploads_before_calling_the_provider() -> None:
    fake = FakeTranscriber("unused")
    with route_client(fake, max_upload_bytes=2048) as client:
        not_audio = client.post(
            "/api/transcribe", files={"audio": ("a.webm", b"plain text", "audio/webm")}
        )
        too_big = client.post(
            "/api/transcribe", files={"audio": ("a.ogg", b"OggS" + b"\0" * 200_000, "audio/ogg")}
        )
        missing = client.post("/api/transcribe", data={"nothing": "here"})
    assert not_audio.status_code == 415
    assert too_big.status_code == 413
    assert missing.status_code == 422
    assert missing.json()["error"]["code"] == "validation_error"
    assert fake.calls == 0


def test_route_is_rate_limited(wav_bytes: bytes) -> None:
    with route_client(FakeTranscriber("hi"), rate_limit_per_minute=2) as client:
        codes = [
            client.post(
                "/api/transcribe", files={"audio": ("a.wav", wav_bytes, "audio/wav")}
            ).status_code
            for _ in range(3)
        ]
    assert codes == [200, 200, 429]
