"""Runtime configuration, read from environment variables (and an optional .env)."""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]
# Model ids in Google's list look like gemini-3.5-flash-lite or gemma-4-31b-it.
_MODEL_ID = re.compile(r"[a-z0-9][a-z0-9.\-]*")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", REPO_ROOT / "backend" / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        # A key pasted into the wrong line must not be echoed in a startup error.
        hide_input_in_errors=True,
    )

    # Speech recognition: Sarvam Saaras (docs.sarvam.ai, checked 2026-12-16).
    sarvam_api_key: SecretStr | None = None
    sarvam_base_url: str = "https://api.sarvam.ai"
    sarvam_stt_model: str = "saaras:v4"
    # codemix keeps English words in Latin script and Hindi in Devanagari, which
    # is what grammar analysis needs. See docs/stt-evaluation.md.
    sarvam_stt_mode: Literal["transcribe", "translate", "verbatim", "translit", "codemix"] = (
        "codemix"
    )
    stt_timeout_seconds: float = 30.0

    # Language analysis: Gemini Interactions API v1 (aistudio.google.com docs).
    gemini_api_key: SecretStr | None = None
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1"
    # The only model that passed the full live request on 2026-12-17; gemini-3.8-flash
    # and the other Flash models were overloaded then. See PROGRESS.md.
    gemini_model: str = "gemini-3.5-flash-lite"
    # "low" worked live with gemini-3.5-flash-lite. gemini-3.8-flash documents
    # low | medium | high and rejects "minimal".
    gemini_thinking_level: Literal["low", "medium", "high"] = "low"
    gemini_max_output_tokens: int = Field(default=8192, ge=512, le=65536)
    llm_timeout_seconds: float = 40.0

    provider_max_retries: int = Field(default=2, ge=0, le=5)
    # Total time one provider call may take, retries included. A retry is only
    # started if it can finish inside this budget. Keep queue timeout + budget
    # below the browser's 70 s request timeout (frontend/src/services/api.ts).
    provider_budget_seconds: float = Field(default=55.0, ge=5)

    # Request limits.
    max_upload_bytes: int = Field(default=10 * 1024 * 1024, ge=1024)
    max_json_body_bytes: int = Field(default=128 * 1024, ge=1024)
    # Sarvam's REST endpoint rejects anything over 30.0 s (verified).
    max_audio_seconds: float = 30.0
    rate_limit_per_minute: int = Field(default=30, ge=1)
    max_concurrent_provider_calls: int = Field(default=8, ge=1)
    provider_queue_timeout_seconds: float = 10.0
    trust_proxy_headers: bool = False

    cors_allowed_origins: Annotated[list[str], NoDecode] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

    demo_fixtures_dir: Path = REPO_ROOT / "demo" / "fixtures"
    # When set, the API also serves the built frontend from this directory.
    frontend_dist_dir: Path | None = None

    log_level: str = "INFO"

    @field_validator("cors_allowed_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("sarvam_api_key", "gemini_api_key", mode="before")
    @classmethod
    def _blank_key_is_missing(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("gemini_model", mode="before")
    @classmethod
    def _plain_model_name(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        value = value.strip()
        if "=" in value:
            raise ValueError(
                "GEMINI_MODEL should hold only the model name. In .env write "
                "GEMINI_MODEL=gemini-3.5-flash-lite, with GEMINI_MODEL= only once."
            )
        if not _MODEL_ID.fullmatch(value):
            raise ValueError(
                "GEMINI_MODEL should be a model name from Google's list, such as "
                "gemini-3.5-flash-lite (lowercase letters, digits, dots and dashes)."
            )
        return value

    @property
    def transcription_configured(self) -> bool:
        return self.sarvam_api_key is not None

    @property
    def analysis_configured(self) -> bool:
        return self.gemini_api_key is not None


@lru_cache
def get_settings() -> Settings:
    return Settings()
