"""Application settings, loaded from environment variables and an optional .env file.

Every setting has a safe default, so the app starts with no .env and no API keys.
"""

from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.languages import LanguageCode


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

    # How long an assistant preview can be confirmed before it expires.
    assistant_pending_ttl_seconds: int = 600

    @field_validator("sarvam_api_key", mode="before")
    @classmethod
    def _blank_key_is_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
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
