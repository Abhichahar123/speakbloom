"""Application errors with one predictable JSON shape.

Every error response is ``{"error": {"code", "message", "retryable"}}``. Messages
are written for learners: they say what happened and what to do next, and never
contain provider responses, stack traces or transcript text.
"""

from __future__ import annotations

import logging
from typing import Literal

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger("speakbloom.errors")

ErrorCode = Literal[
    "validation_error",
    "payload_too_large",
    "unsupported_media_type",
    "audio_empty",
    "audio_too_long",
    "audio_unreadable",
    "no_speech_detected",
    "rate_limited",
    "server_busy",
    "provider_not_configured",
    "provider_unavailable",
    "provider_timeout",
    "provider_bad_output",
    "demo_fixture_mismatch",
    "not_found",
    "internal_error",
]


class AppError(Exception):
    def __init__(
        self,
        code: ErrorCode,
        message: str,
        *,
        status_code: int,
        retryable: bool = False,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.retryable = retryable


def error_body(code: ErrorCode, message: str, retryable: bool) -> dict[str, object]:
    return {"error": {"code": code, "message": message, "retryable": retryable}}


# Errors raised by provider adapters. Kept as functions so wording stays in one place.


def provider_not_configured(what: str) -> AppError:
    return AppError(
        "provider_not_configured",
        f"{what} isn't set up on this server yet. You can still try the demo journeys.",
        status_code=503,
    )


def provider_unavailable(what: str) -> AppError:
    return AppError(
        "provider_unavailable",
        f"{what} is having trouble right now. Your recording is safe, so please try again "
        "in a moment.",
        status_code=503,
        retryable=True,
    )


def provider_timeout(what: str) -> AppError:
    return AppError(
        "provider_timeout",
        f"{what} took too long to respond. Your recording is safe, so please try again.",
        status_code=504,
        retryable=True,
    )


def provider_bad_output(what: str) -> AppError:
    return AppError(
        "provider_bad_output",
        f"{what} gave an answer we couldn't trust, so we didn't show it. Please try again.",
        status_code=502,
        retryable=True,
    )


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            error_body(exc.code, exc.message, exc.retryable), status_code=exc.status_code
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        # Field locations only; never echo submitted values (they may be transcripts).
        fields = sorted(
            {
                ".".join(str(part) for part in err.get("loc", ()) if part != "body")
                for err in exc.errors()
            }
        )
        detail = f" Check: {', '.join(f for f in fields if f)}." if fields else ""
        return JSONResponse(
            error_body(
                "validation_error", f"The request wasn't in the expected format.{detail}", False
            ),
            status_code=422,
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        if exc.status_code == 404:
            return JSONResponse(error_body("not_found", "Not found.", False), status_code=404)
        if exc.status_code == 405:
            return JSONResponse(
                error_body("validation_error", "Method not allowed.", False), status_code=405
            )
        return JSONResponse(
            error_body("internal_error", "Something went wrong.", exc.status_code >= 500),
            status_code=exc.status_code,
        )

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled error: %s", type(exc).__name__)
        return JSONResponse(
            error_body(
                "internal_error",
                "Something went wrong on our side. Please try again.",
                True,
            ),
            status_code=500,
        )
