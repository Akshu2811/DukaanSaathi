"""Application settings, loaded from environment variables and an optional .env file.

Every setting has a safe default, so the app starts with no .env and no API keys.
"""

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.languages import LanguageCode

# The value .env.example ships with. It is never a real key.
SARVAM_KEY_PLACEHOLDER = "paste_your_sarvam_api_key_here"

# The only Sarvam models DukaanSaathi may call: the three Sarvam's written Zero Data Retention
# confirmation lists (effective 9 December 2026; docs/architecture.md, "Sarvam Zero Data
# Retention"). Exact identifiers. Adding a model is a deliberate code and documentation change.
ZDR_MODELS = {
    "llm": ("SARVAM_LLM_MODEL", "sarvam-105b"),
    "stt": ("SARVAM_STT_MODEL", "saaras:v4"),
    "tts": ("SARVAM_TTS_MODEL", "bulbul:v4-flash"),
}


class Settings(BaseSettings):
    # Running natively from backend/ picks up the repo-root .env; Docker Compose passes
    # variables in directly.
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        # A refused startup must never print the settings it was given (the API key among them).
        hide_input_in_errors=True,
    )

    # "development" (default: plain HTTP on localhost / the LAN) or "production". Production
    # refuses to start unless the session cookie is Secure (see _production_is_secure below).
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
    # keyed by the signed-in session's shop (Round 3 Module 4).
    voice_stt_requests_per_minute: int = Field(default=20, ge=1)

    # Text-to-speech with TTS_PROVIDER=sarvam (milestone 2E-2; see docs/providers.md).
    sarvam_tts_model: str = "bulbul:v4-flash"
    # One bulbul:v4-flash persona per language (<name>_<language>_<style>; see docs/providers.md).
    # en / hi: Sarvam's first "customer care" recommendations; te: one of the two documented
    # Telugu conversation personas (Sarvam recommends none for te-IN). A persona's language tag
    # must match its language: the provider refuses a mismatch instead of using another
    # language's voice. (bulbul:v3 speaker names such as "ishita" still work with bulbul:v3.)
    sarvam_tts_speaker_en: str = "aparna_en_companion"
    sarvam_tts_speaker_hi: str = "aparna_hi_customer"
    sarvam_tts_speaker_te: str = "kavitha_te_conversation"
    # Sarvam's documented number / date normalization before synthesis (default off at Sarvam).
    sarvam_tts_preprocessing: bool = True
    # How long a speech request waits for Sarvam; the background call can run longer.
    sarvam_tts_timeout_seconds: float = Field(default=10.0, gt=0)
    # Spoken replies per shop per minute, per backend process (a demo-level credit guard).
    voice_tts_requests_per_minute: int = Field(default=30, ge=1)

    # How long an assistant preview can be confirmed before it expires.
    assistant_pending_ttl_seconds: int = 600

    # Authentication (Round 3, Module 4). A session lasts this long from login (not sliding).
    auth_session_hours: int = Field(default=12, ge=1, le=720)
    # Send the session cookie only over HTTPS. Turn on whenever the app is served over HTTPS;
    # off by default because the local demo runs on plain http://localhost.
    auth_cookie_secure: bool = False
    # scrypt cost (N, a power of two) for NEW password hashes; each hash stores its own cost.
    # 2**17 with r=8, p=1 follows OWASP's scrypt guidance. Tests lower it to stay fast.
    auth_scrypt_n: int = Field(default=2**17, ge=2**10, le=2**20)
    # Failed logins per username before further attempts are refused for the lockout window
    # (in memory, per backend process).
    auth_max_failed_logins: int = Field(default=5, ge=1)
    auth_lockout_minutes: int = Field(default=15, ge=1)
    # Login admission (modules/auth/gate.py): at most this many logins run (and hash) at once,
    # at most AUTH_LOGIN_QUEUE more wait; any further login gets 503 LOGIN_BUSY. Each scrypt
    # check at the default cost needs 128 MiB, so 4 bound hashing memory to about 512 MiB.
    auth_login_concurrency: int = Field(default=4, ge=1, le=16)
    auth_login_queue: int = Field(default=64, ge=0, le=1024)
    # Sign-up (POST /api/auth/register): anyone who can reach the app may create a shop and its owner.
    # Turn it off (AUTH_SIGNUP_ENABLED=false) where that is not wanted; shops are then created only by
    # scripts/manage_users.py. At most this many shops can be created per hour (in memory, per process).
    auth_signup_enabled: bool = True
    auth_signup_max_per_hour: int = Field(default=20, ge=1, le=1000)

    @field_validator("sarvam_api_key", mode="before")
    @classmethod
    def _blank_key_is_none(cls, value: object) -> object:
        # A blank value, or the .env.example placeholder not yet replaced, means "no key".
        if isinstance(value, str) and (not value.strip() or value.strip() == SARVAM_KEY_PLACEHOLDER):
            return None
        return value

    @field_validator("auth_scrypt_n")
    @classmethod
    def _power_of_two(cls, value: int) -> int:
        if value & (value - 1):
            raise ValueError("auth_scrypt_n must be a power of two")
        return value

    @field_validator("stt_provider", "tts_provider", "llm_provider", mode="before")
    @classmethod
    def _normalize_provider(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value

    @field_validator("app_env", mode="before")
    @classmethod
    def _normalize_env(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @model_validator(mode="after")
    def _sarvam_models_are_covered(self) -> "Settings":
        # A provider set to sarvam may only use the model the ZDR confirmation lists. Startup
        # fails instead of silently sending requests outside that scope (or falling back to mock).
        # A provider not set to sarvam sends nothing to Sarvam, so its model is not checked.
        configured = {
            "llm": (self.llm_provider, self.sarvam_llm_model),
            "stt": (self.stt_provider, self.sarvam_stt_model),
            "tts": (self.tts_provider, self.sarvam_tts_model),
        }
        for kind, (provider, model) in configured.items():
            variable, allowed = ZDR_MODELS[kind]
            if provider == "sarvam" and model != allowed:
                raise ValueError(
                    f"{kind.upper()}_PROVIDER=sarvam requires {variable}={allowed} (the model Sarvam's "
                    f"zero-data-retention confirmation covers); got {model!r}."
                )
        return self

    @model_validator(mode="after")
    def _production_is_secure(self) -> "Settings":
        # Round 3 Module 4: production must not run with a cookie that travels over plain HTTP.
        # Startup fails (the settings cannot be built) instead of running insecurely.
        if self.is_production:
            if not self.auth_cookie_secure:
                raise ValueError(
                    "APP_ENV=production requires AUTH_COOKIE_SECURE=true (serve the app over HTTPS)."
                )
            insecure = [o for o in self.cors_origin_list if not o.lower().startswith("https://")]
            if insecure:
                raise ValueError(
                    "APP_ENV=production requires https:// CORS_ORIGINS; got: " + ", ".join(insecure)
                )
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
