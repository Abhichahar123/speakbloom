"""Check the Gemini setup from the command line.

    cd backend
    uv run python -m app.check_gemini

Sends a few requests, from the simplest up to the real feedback request, and
prints what Gemini answered at each step, including its error code and message.
If your settings fail, the same steps run for a few documented alternatives (the
other API version, other Flash models), so a change to ``.env`` can be based on
evidence. Only a fixed sample answer is sent, never learner data, nothing is
retried, and the API key is never printed.
"""

from __future__ import annotations

import asyncio
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import httpx

from app.config import Settings
from app.prompts import ANALYSIS_SYSTEM_INSTRUCTION, analysis_input
from app.services.gemini import error_details, interaction_body, interactions_url
from app.services.language_analysis import ANALYSIS_SCHEMA

Out = Callable[[str], None]

SAMPLE_ANSWER = (
    "Hello, my name is Priya. I am belong to Delhi. I completed my graduation last year. "
    "I am interested in software development."
)
TINY_SCHEMA = {
    "type": "object",
    "properties": {"word": {"type": "string"}},
    "required": ["word"],
}
# Models from the Interactions API model list (aistudio.google.com docs, read 2026-12-16).
OTHER_MODELS = ("gemini-3.7-flash", "gemini-3.5-flash")
# The docs' own examples call v1beta; v1 is documented as supporting Interactions too.
API_VERSIONS = {"/v1": "/v1beta", "/v1beta": "/v1"}
TIMEOUT_SECONDS = 60.0


@dataclass(frozen=True)
class Candidate:
    label: str
    settings: Settings
    env_line: str | None  # what to put in .env to use it; None for the current settings


@dataclass(frozen=True)
class Step:
    name: str
    ok: bool
    detail: str


def candidates(settings: Settings) -> list[Candidate]:
    found = [Candidate(f"Your settings: {settings.gemini_model}", settings, None)]
    base = settings.gemini_base_url.rstrip("/")
    for suffix, other in API_VERSIONS.items():
        if base.endswith(suffix):
            other_base = base[: -len(suffix)] + other
            found.append(
                Candidate(
                    f"Same model on the other API version: {other_base}",
                    settings.model_copy(update={"gemini_base_url": other_base}),
                    f"GEMINI_BASE_URL={other_base}",
                )
            )
            break
    for model in OTHER_MODELS:
        if model != settings.gemini_model:
            found.append(
                Candidate(
                    f"Another model: {model}",
                    settings.model_copy(update={"gemini_model": model}),
                    f"GEMINI_MODEL={model}",
                )
            )
    return found


def steps_for(settings: Settings) -> list[tuple[str, dict[str, Any]]]:
    simple: dict[str, Any] = {
        "model": settings.gemini_model,
        "input": "Reply with the single word OK.",
        "store": False,
    }
    thinking = {
        **simple,
        "generation_config": {
            "thinking_level": settings.gemini_thinking_level,
            "max_output_tokens": settings.gemini_max_output_tokens,
        },
    }
    structured = {
        **thinking,
        "input": 'Reply with JSON: {"word": "OK"}.',
        "response_format": {
            "type": "text",
            "mime_type": "application/json",
            "schema": TINY_SCHEMA,
        },
    }
    real = interaction_body(
        settings,
        system_instruction=ANALYSIS_SYSTEM_INSTRUCTION,
        user_input=analysis_input("Tell me about yourself.", SAMPLE_ANSWER),
        schema=ANALYSIS_SCHEMA,
    )
    return [
        ("1. One-word request", simple),
        ("2. With thinking settings", thinking),
        ("3. With structured JSON output", structured),
        ("4. The real feedback request (sample answer)", real),
    ]


async def run_step(
    client: httpx.AsyncClient, url: str, key: str, name: str, body: dict[str, Any]
) -> Step:
    started = time.monotonic()
    try:
        response = await client.post(
            url, headers={"x-goog-api-key": key}, json=body, timeout=TIMEOUT_SECONDS
        )
    except httpx.TimeoutException:
        return Step(name, False, f"no answer within {TIMEOUT_SECONDS:.0f} s")
    except httpx.HTTPError as error:
        return Step(name, False, f"network error ({type(error).__name__}): could not reach Google")
    seconds = time.monotonic() - started

    if response.status_code != 200:
        code, message = error_details(response)
        if code == "unknown" and not message:
            message = " ".join(response.text.split())
        return Step(
            name,
            False,
            f"HTTP {response.status_code} after {seconds:.1f} s; code={code}; "
            f"message={message[:400]}",
        )
    try:
        payload = response.json()
    except ValueError:
        return Step(name, False, f"HTTP 200 after {seconds:.1f} s, but the body was not JSON")
    status = payload.get("status") if isinstance(payload, dict) else None
    text = _output_text(payload)
    detail = f"HTTP 200 after {seconds:.1f} s; status={status}; output={text[:80]!r}"
    return Step(name, status == "completed" and bool(text), detail)


def _output_text(payload: Any) -> str:
    if not isinstance(payload, dict):
        return ""
    parts = [
        str(content.get("text", ""))
        for step in payload.get("steps") or []
        if isinstance(step, dict) and step.get("type") == "model_output"
        for content in step.get("content") or []
        if isinstance(content, dict) and content.get("type") == "text"
    ]
    return " ".join("".join(parts).split())


async def check_candidate(
    client: httpx.AsyncClient, candidate: Candidate, key: str, out: Out
) -> bool:
    """Runs the steps in order and stops at the first failure."""
    url = interactions_url(candidate.settings)
    out(f"\n{candidate.label}")
    for name, body in steps_for(candidate.settings):
        step = await run_step(client, url, key, name, body)
        out(f"   {'OK    ' if step.ok else 'FAILED'} {step.name}: {step.detail}")
        if not step.ok:
            return False
    return True


async def run_check(settings: Settings, client: httpx.AsyncClient, out: Out = print) -> int:
    if settings.gemini_api_key is None:
        out("GEMINI_API_KEY is not set. Add it to the .env file in the project folder.")
        return 1
    key = settings.gemini_api_key.get_secret_value()

    def say(line: str) -> None:
        out(line.replace(key, "[key hidden]"))

    say(f"Checking Gemini at {interactions_url(settings)}")
    say("Only a fixed sample answer is sent. Your API key is not printed.")

    current, *alternatives = candidates(settings)
    if await check_candidate(client, current, key, say):
        say("\nGemini works with your settings right now.")
        say("If the app still fails, run this again when it does and send the output.")
        return 0

    for candidate in alternatives:
        if await check_candidate(client, candidate, key, say):
            say(f"\nYour settings failed, but this passed every step just now: {candidate.label}")
            say("To use it, add this line to your .env file, then restart the app:")
            say(f"   {candidate.env_line}")
            return 1
    say("\nNothing passed every step. Send this whole output so the cause can be found.")
    return 1


async def main() -> int:
    async with httpx.AsyncClient() as client:
        return await run_check(Settings(), client)


if __name__ == "__main__":
    # Google's messages are ASCII, but a redirected Windows console may not be UTF-8.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    sys.exit(asyncio.run(main()))
