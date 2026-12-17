"""Minimal client for the Gemini Interactions API (v1), structured JSON output only.

Contract (aistudio.google.com docs, checked 2026-12-16):
- POST {base}/interactions with header ``x-goog-api-key``.
- Body: model, input, system_instruction (string), generation_config
  {thinking_level, max_output_tokens}, response_format {type: "text",
  mime_type: "application/json", schema}, store.
- Interactions are STORED by default (1 day on the free tier, 55 days paid).
  We always send ``store: false`` so learner transcripts are not retained as
  interaction objects.
- Response: ``status`` (completed | incomplete | failed | ...) and ``steps``;
  the answer is in steps of type "model_output" with content {type: "text"}.
"""

from __future__ import annotations

import asyncio
import copy
import json
import logging
from typing import Any

import httpx
from pydantic import BaseModel

from app.config import Settings
from app.errors import AppError, provider_bad_output, provider_unavailable
from app.services.http_retry import Sleep, send_with_retries

logger = logging.getLogger("speakbloom.gemini")

# JSON Schema keywords Gemini ignores or doesn't support; stripped to keep the
# compiled schema small. Lengths are validated by Pydantic after parsing.
_DROP_KEYS = frozenset(
    {
        "title",
        "default",
        "maxLength",
        "minLength",
        "examples",
        "minProperties",
        "maxProperties",
        "uniqueItems",
    }
)


def gemini_schema(model: type[BaseModel]) -> dict[str, Any]:
    """Pydantic JSON schema → the subset Gemini's constrained decoding supports.

    Inlines $defs references, turns ``anyOf [X, null]`` into ``type: [X, "null"]``
    and drops unsupported keywords.
    """
    raw = model.model_json_schema()
    defs = raw.pop("$defs", {})

    def resolve(node: Any) -> Any:
        if isinstance(node, list):
            return [resolve(item) for item in node]
        if not isinstance(node, dict):
            return node
        if "$ref" in node:
            name = node["$ref"].rsplit("/", 1)[-1]
            merged = {**copy.deepcopy(defs[name]), **{k: v for k, v in node.items() if k != "$ref"}}
            return resolve(merged)
        if "anyOf" in node:
            options = [resolve(option) for option in node["anyOf"]]
            non_null = [o for o in options if o.get("type") != "null"]
            if (
                len(non_null) == 1
                and len(options) == 2
                and isinstance(non_null[0].get("type"), str)
            ):
                merged = {**non_null[0], "type": [non_null[0]["type"], "null"]}
                extras = {k: v for k, v in node.items() if k not in ("anyOf", *_DROP_KEYS)}
                return {**merged, **extras}
            node = {**node, "anyOf": options}
        return {key: resolve(value) for key, value in node.items() if key not in _DROP_KEYS}

    schema = resolve(raw)
    assert "$ref" not in json.dumps(schema)
    return schema  # type: ignore[no-any-return]


def interactions_url(settings: Settings) -> str:
    return f"{settings.gemini_base_url.rstrip('/')}/interactions"


def interaction_body(
    settings: Settings,
    *,
    system_instruction: str,
    user_input: str,
    schema: dict[str, Any],
    model: str | None = None,
) -> dict[str, Any]:
    """The request body the app sends. Shared with ``app.check_gemini`` so the check
    command sends exactly what the app sends."""
    return {
        "model": model or settings.gemini_model,
        "input": user_input,
        "system_instruction": system_instruction,
        "generation_config": {
            "thinking_level": settings.gemini_thinking_level,
            "max_output_tokens": settings.gemini_max_output_tokens,
        },
        "response_format": {
            "type": "text",
            "mime_type": "application/json",
            "schema": schema,
        },
        "store": False,
    }


class GeminiClient:
    def __init__(
        self, client: httpx.AsyncClient, settings: Settings, *, sleep: Sleep | None = None
    ) -> None:
        if settings.gemini_api_key is None:
            raise ValueError("Gemini API key is required")
        self._client = client
        self._settings = settings
        self._key = settings.gemini_api_key.get_secret_value()
        self._sleep = sleep

    @property
    def model(self) -> str:
        return self._settings.gemini_model

    async def generate_json(
        self, *, system_instruction: str, user_input: str, schema: dict[str, Any], what: str
    ) -> Any:
        settings = self._settings
        body = interaction_body(
            settings, system_instruction=system_instruction, user_input=user_input, schema=schema
        )
        url = interactions_url(settings)

        async def send() -> httpx.Response:
            return await self._client.post(
                url,
                headers={"x-goog-api-key": self._key},
                json=body,
                timeout=settings.llm_timeout_seconds,
            )

        response = await send_with_retries(
            send,
            retries=settings.provider_max_retries,
            what=what,
            provider="gemini",
            attempt_timeout=settings.llm_timeout_seconds,
            budget_seconds=settings.provider_budget_seconds,
            sleep=self._sleep or asyncio.sleep,
        )
        if response.status_code != 200:
            raise _map_error(response, what, secret=self._key)

        try:
            payload = response.json()
        except ValueError:
            logger.warning("Gemini returned non-JSON body")
            raise provider_bad_output(what) from None
        if not isinstance(payload, dict):
            raise provider_bad_output(what)

        status = payload.get("status")
        if status != "completed":
            # incomplete = hit max_output_tokens; failed/cancelled = provider side.
            logger.warning("Gemini interaction status=%s", status)
            if status in ("failed", "cancelled"):
                raise provider_unavailable(what)
            raise provider_bad_output(what)

        text = _output_text(payload)
        if not text:
            logger.warning("Gemini response had no model_output text")
            raise provider_bad_output(what)
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            logger.warning("Gemini output was not valid JSON")
            raise provider_bad_output(what) from None


def _output_text(payload: dict[str, Any]) -> str:
    parts: list[str] = []
    for step in payload.get("steps") or []:
        if not isinstance(step, dict) or step.get("type") != "model_output":
            continue
        for content in step.get("content") or []:
            if isinstance(content, dict) and content.get("type") == "text":
                text = content.get("text")
                if isinstance(text, str):
                    parts.append(text)
    return "".join(parts).strip()


def error_details(response: httpx.Response) -> tuple[str, str]:
    """(code, message) from an error body.

    The Interactions docs show ``{"error": {"code": "<string>", "message": ...}}``.
    The live endpoint was seen (2026-12-17, request without a key) answering with
    the Google API shape wrapped in a list: ``[{"error": {"code": 403, "message":
    ..., "status": "PERMISSION_DENIED"}}]``. Both are read; ``status`` wins when present.
    """
    try:
        payload = response.json()
    except ValueError:
        return "unknown", ""
    if isinstance(payload, list) and payload:
        payload = payload[0]
    error = payload.get("error") if isinstance(payload, dict) else None
    if not isinstance(error, dict):
        return "unknown", ""
    code = error.get("status") or error.get("code") or "unknown"
    message = error.get("message")
    return str(code), " ".join(str(message).split()) if message else ""


def _map_error(response: httpx.Response, what: str, *, secret: str) -> AppError:
    code, message = error_details(response)
    if response.status_code >= 429:
        # Rate-limit and server-side errors describe the provider, not the request,
        # so their message is logged (shortened, key removed just in case). Other 4xx
        # messages can quote the request (learner text), so only their code is logged.
        message = message.replace(secret, "[key]")[:200]
        logger.warning(
            "Gemini error http=%d code=%s message=%s", response.status_code, code, message
        )
    else:
        logger.warning("Gemini error http=%d code=%s", response.status_code, code)
    error = provider_unavailable(what)
    if response.status_code in (400, 401, 403, 404):
        # A request or configuration problem on our side; retrying won't fix it.
        error.retryable = False
        error.message = (
            f"{what} isn't working on this server right now. You can try the demo journeys."
        )
    return error
