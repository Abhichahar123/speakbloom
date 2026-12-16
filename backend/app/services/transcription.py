"""Speech-to-text. One small interface, one provider (Sarvam Saaras).

Contract details (docs.sarvam.ai, checked 2026-12-16; behaviour verified live):
- POST {base}/speech-to-text, header ``api-subscription-key``, multipart
  ``file`` + ``model`` + ``mode`` + ``language_code``.
- 200 → ``{request_id, transcript, language_code, language_probability}``.
  Silence returns 200 with an empty transcript.
- 400 ``invalid_request_error`` covers over-length audio ("Audio duration exceeds
  the maximum limit of 30 seconds") and unreadable files ("Failed to read the
  file, please check the audio format").
- 403 bad key, 402 no credits, 429 rate limits, 5xx transient.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Protocol

import httpx

from app.config import Settings
from app.errors import AppError, provider_bad_output, provider_unavailable
from app.services.audio import ValidatedAudio
from app.services.http_retry import Sleep, send_with_retries

logger = logging.getLogger("speakbloom.stt")

WHAT = "Speech recognition"


@dataclass(frozen=True)
class TranscriptionResult:
    provider: str
    model: str
    mode: str
    transcript: str
    language_code: str | None


class Transcriber(Protocol):
    async def transcribe(self, audio: ValidatedAudio) -> TranscriptionResult: ...


class SarvamTranscriber:
    def __init__(
        self, client: httpx.AsyncClient, settings: Settings, *, sleep: Sleep | None = None
    ) -> None:
        if settings.sarvam_api_key is None:
            raise ValueError("Sarvam API key is required")
        self._client = client
        self._settings = settings
        self._key = settings.sarvam_api_key.get_secret_value()
        self._sleep = sleep

    async def transcribe(self, audio: ValidatedAudio) -> TranscriptionResult:
        settings = self._settings
        url = f"{settings.sarvam_base_url.rstrip('/')}/speech-to-text"
        form = {
            "model": settings.sarvam_stt_model,
            "mode": settings.sarvam_stt_mode,
            "language_code": "unknown",  # auto-detect: learners mix Hindi and English
        }

        async def send() -> httpx.Response:
            return await self._client.post(
                url,
                headers={"api-subscription-key": self._key},
                data=form,
                files={"file": (audio.filename, audio.data, audio.format.mime_type)},
                timeout=settings.stt_timeout_seconds,
            )

        response = await send_with_retries(
            send,
            retries=settings.provider_max_retries,
            what=WHAT,
            provider="sarvam",
            attempt_timeout=settings.stt_timeout_seconds,
            budget_seconds=settings.provider_budget_seconds,
            sleep=self._sleep or asyncio.sleep,
        )
        if response.status_code != 200:
            raise _map_error(response)

        try:
            payload = response.json()
        except ValueError:
            logger.warning("Sarvam returned non-JSON body")
            raise provider_bad_output(WHAT) from None
        transcript = payload.get("transcript") if isinstance(payload, dict) else None
        if not isinstance(transcript, str):
            logger.warning("Sarvam response missing transcript")
            raise provider_bad_output(WHAT)

        language = payload.get("language_code")
        return TranscriptionResult(
            provider="sarvam",
            model=settings.sarvam_stt_model,
            mode=settings.sarvam_stt_mode,
            transcript=transcript.strip(),
            language_code=language if isinstance(language, str) else None,
        )


def _map_error(response: httpx.Response) -> AppError:
    code, message = _error_details(response)
    # Log the provider code and status only; messages can echo request details.
    logger.warning("Sarvam error status=%d code=%s", response.status_code, code)
    lowered = message.lower()
    if response.status_code == 400 and "duration" in lowered:
        return AppError(
            "audio_too_long",
            "That recording is longer than 30 seconds. Please record a shorter answer.",
            status_code=400,
        )
    if response.status_code == 400 and ("read the file" in lowered or "file type" in lowered):
        return AppError(
            "audio_unreadable",
            "We couldn't read that audio file. It may be damaged. Please record again or try "
            "a different file.",
            status_code=400,
        )
    if response.status_code in (401, 402, 403) or response.status_code == 400:
        # Our configuration or account is wrong; retrying won't help the learner.
        error = provider_unavailable(WHAT)
        error.retryable = False
        error.message = (
            "Speech recognition isn't working on this server right now. You can type your "
            "answer instead, or try the demo journeys."
        )
        return error
    return provider_unavailable(WHAT)


def _error_details(response: httpx.Response) -> tuple[str, str]:
    try:
        body = response.json()
    except ValueError:
        return "unknown", ""
    if isinstance(body, dict):
        error = body.get("error")
        if isinstance(error, dict):
            return str(error.get("code", "unknown")), str(error.get("message", ""))
        detail = body.get("detail")
        if isinstance(detail, str):
            return "detail", detail
    return "unknown", ""
