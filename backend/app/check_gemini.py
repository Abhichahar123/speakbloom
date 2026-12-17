"""Check the Gemini setup from the command line.

    cd backend
    uv run python -m app.check_gemini

Sends a few requests, from the simplest up to the real feedback request, and
prints what Gemini answered at each step, including its error code and message.
If your settings fail, the same steps run for documented alternatives (each Flash
model on both API versions) until one passes every step, so a change to ``.env``
can be based on evidence. Only a fixed sample answer is sent, never learner data, nothing is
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
from pydantic import ValidationError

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
# Models from the Interactions API model list (aistudio.google.com docs, read 2026-12-16),
# newest first. Each is only recommended after passing the app's exact request.
OTHER_MODELS = (
    "gemini-3.8-flash",
    "gemini-3.7-flash",
    "gemini-3.6-flash",
    "gemini-3.5-flash",
    "gemini-3.5-flash-lite",
    "gemini-2.5-flash",
)
# The docs' own examples call v1beta; v1 is documented as supporting Interactions too.
API_VERSIONS = {"/v1": "/v1beta", "/v1beta": "/v1"}
# A one-word reply that takes longer than this is no use to the app anyway.
QUICK_TIMEOUT_SECONDS = 25.0
TIMEOUT_SECONDS = 60.0
BUSY_STATUSES = frozenset({429, 500, 502, 503, 504})


@dataclass(frozen=True)
class Candidate:
    label: str
    settings: Settings
    env_lines: tuple[str, ...]  # what to put in .env to use it; empty for your settings


@dataclass(frozen=True)
class Step:
    name: str
    ok: bool
    detail: str
    busy: bool = False  # Google overloaded or not answering, rather than refusing


def candidates(settings: Settings) -> list[Candidate]:
    """Your settings first, then each model on your API version and then the other one."""
    base = settings.gemini_base_url.rstrip("/")
    bases = [base]
    for suffix, other in API_VERSIONS.items():
        if base.endswith(suffix):
            bases.append(base[: -len(suffix)] + other)
            break
    models = [settings.gemini_model, *(m for m in OTHER_MODELS if m != settings.gemini_model)]
    found = []
    for model in models:
        for url in bases:
            lines = []
            if url != base:
                lines.append(f"GEMINI_BASE_URL={url}")
            if model != settings.gemini_model:
                lines.append(f"GEMINI_MODEL={model}")
            version = url.rsplit("/", 1)[-1]
            label = f"{model} on {version}" + ("" if lines else " (your settings)")
            update = {"gemini_base_url": url, "gemini_model": model}
            found.append(Candidate(label, settings.model_copy(update=update), tuple(lines)))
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
    client: httpx.AsyncClient,
    url: str,
    key: str,
    name: str,
    body: dict[str, Any],
    wait_seconds: float = TIMEOUT_SECONDS,
) -> Step:
    started = time.monotonic()
    try:
        response = await client.post(
            url, headers={"x-goog-api-key": key}, json=body, timeout=wait_seconds
        )
    except httpx.TimeoutException:
        return Step(name, False, f"no answer within {wait_seconds:.0f} s", busy=True)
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
            busy=response.status_code in BUSY_STATUSES,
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
) -> Step | None:
    """Runs the steps in order and stops at the first failure, which it returns."""
    url = interactions_url(candidate.settings)
    out(f"\n{candidate.label}")
    for index, (name, body) in enumerate(steps_for(candidate.settings)):
        wait = QUICK_TIMEOUT_SECONDS if index == 0 else TIMEOUT_SECONDS
        step = await run_step(client, url, key, name, body, wait)
        out(f"   {'OK    ' if step.ok else 'FAILED'} {step.name}: {step.detail}")
        if not step.ok:
            return step
    return None


async def run_check(settings: Settings, client: httpx.AsyncClient, out: Out = print) -> int:
    if settings.gemini_api_key is None:
        out("GEMINI_API_KEY is not set. Add it to the .env file in the project folder.")
        return 1
    key = settings.gemini_api_key.get_secret_value()

    def say(line: str) -> None:
        out(line.replace(key, "[key hidden]"))

    say(f"Checking Gemini at {interactions_url(settings)}")
    say("Only a fixed sample answer is sent. Your API key is not printed.")
    say("If your settings fail, other models are tried too. This can take a few minutes.")

    current, *alternatives = candidates(settings)
    first = await check_candidate(client, current, key, say)
    if first is None:
        say("\nGemini works with your settings right now.")
        say("If the app still fails, run this again when it does and send the output.")
        return 0

    failures = [first]
    for candidate in alternatives:
        failure = await check_candidate(client, candidate, key, say)
        if failure is None:
            say(f"\nYour settings failed, but this passed every step just now: {candidate.label}")
            say("To use it, add these lines to your .env file, then restart the app:")
            for line in candidate.env_lines:
                say(f"   {line}")
            return 1
        failures.append(failure)

    say("\nNothing passed every step.")
    if all(failure.busy for failure in failures):
        say("Every failure was Google being busy or not answering (HTTP 429/5xx or no answer),")
        say("not a problem with your key or this app. Try again later; the demo journeys work")
        say("meanwhile.")
    else:
        say("Google refused at least one request (see the codes above).")
    say("Send this whole output so the cause can be found.")
    return 1


def load_settings(out: Out = print, factory: Callable[[], Settings] = Settings) -> Settings | None:
    """Settings, or None after explaining what is wrong (without echoing values)."""
    try:
        return factory()
    except ValidationError as error:
        out("Your settings have a problem, so nothing was sent to Google:")
        for item in error.errors(include_input=False):
            out(f"   {item['msg'].removeprefix('Value error, ')}")
        out("Fix the line in your .env file, then run this again.")
        return None


async def main() -> int:
    settings = load_settings()
    if settings is None:
        return 1
    async with httpx.AsyncClient() as client:
        return await run_check(settings, client)


if __name__ == "__main__":
    # Google's messages are ASCII, but a redirected Windows console may not be UTF-8.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    sys.exit(asyncio.run(main()))
