"""Application settings, loaded from environment variables and an optional .env file.

Every setting has a safe default, so the app starts with no .env and no API keys.
"""

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.languages import LanguageCode

# The value .env.example ships with. It is never a real key.
SARVAM_KEY_PLACEHOLDER = "paste_your_sarvam_api_key_here"


class Settings(BaseSettings):
    # Running natively from backend/ picks up the repo-root .env; Docker Compose passes
    # variables in directly.
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    database_url: str = "sqlite:///./data/dukaansaathi.db"
    cors_origins: str = "http://localhost:5173"
    business_timezone: str = "Asia/Kolkata"
    default_language: LanguageCode = "en"

    stt_provider: str = "mock"
    tts_provider: str = "mock"
    llm_provider: str = "mock"

    sarvam_api_key: str | None = None
    # The Sarvam chat model used when LLM_PROVIDER=sarvam (see docs/providers.md).
    sarvam_llm_model: str = "sarvam-105b"
    # How long the chat waits for Sarvam; after it the chat uses the rule-based parser. The
    # background call can run longer (see app/providers/sarvam.py for what is guaranteed).
    sarvam_timeout_seconds: float = 10.0

    # Speech-to-text with STT_PROVIDER=sarvam (milestone 2E-1; see docs/providers.md).
    sarvam_stt_model: str = "saaras:v4"
    # transcribe (default) or codemix / verbatim / translit. Never translate: that mode
    # outputs English, and the assistant must read what the shopkeeper actually said.
    sarvam_stt_mode: Literal["transcribe", "codemix", "verbatim", "translit"] = "transcribe"
    # How long a voice request waits for Sarvam; the background call can run longer.
    sarvam_stt_timeout_seconds: float = 15.0
    # Transcriptions per shop per minute, per backend process. A demo-level guard on credits,
    # keyed by X-Shop-Id (not authentication).
    voice_stt_requests_per_minute: int = Field(default=20, ge=1)

    # How long an assistant preview can be confirmed before it expires.
    assistant_pending_ttl_seconds: int = 600

    @field_validator("sarvam_api_key", mode="before")
    @classmethod
    def _blank_key_is_none(cls, value: object) -> object:
        # A blank value, or the .env.example placeholder not yet replaced, means "no key".
        if isinstance(value, str) and (not value.strip() or value.strip() == SARVAM_KEY_PLACEHOLDER):
            return None
        return value

    @field_validator("stt_provider", "tts_provider", "llm_provider", mode="before")
    @classmethod
    def _normalize_provider(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
