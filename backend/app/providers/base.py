"""Replaceable interfaces for speech-to-text, text-to-speech and the LLM.

Business logic depends only on these interfaces, never on a vendor SDK.
The LLM interface returns data only: it is never given database access or tools.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

from app.core.languages import LanguageCode


class ProviderUnavailableError(RuntimeError):
    """The provider is not configured or cannot be reached. Callers fall back to typed input.

    `reason` is a short, stable code for the caller (for example "timeout", "quota"). The
    message and the reason never contain the API key, the audio or a transcript.
    """

    def __init__(self, message: str = "The provider is unavailable.", *, reason: str = "unavailable") -> None:
        super().__init__(message)
        self.reason = reason


@dataclass(frozen=True)
class Transcript:
    text: str
    # te / hi / en, or None when the speech was in another language or none was reported.
    language: LanguageCode | None
    # How sure the provider is about the detected LANGUAGE (0 to 1), when it detected one.
    # It is not a confidence in the words of the transcript: Sarvam reports none.
    language_probability: float | None = None


@dataclass(frozen=True)
class SynthesizedSpeech:
    audio: bytes
    mime_type: str


class SpeechToTextProvider(ABC):
    name: str

    @property
    @abstractmethod
    def available(self) -> bool: ...

    @abstractmethod
    async def transcribe(
        self, audio: bytes, mime_type: str, language: LanguageCode | None = None
    ) -> Transcript:
        """Transcribe the audio. If language is None, the provider should auto-detect it."""


class TextToSpeechProvider(ABC):
    name: str

    @property
    @abstractmethod
    def available(self) -> bool: ...

    @abstractmethod
    async def synthesize(self, text: str, language: LanguageCode) -> SynthesizedSpeech: ...


class LLMProvider(ABC):
    name: str

    @property
    @abstractmethod
    def available(self) -> bool: ...

    @abstractmethod
    async def complete_json(
        self, system_prompt: str, user_message: str, json_schema: dict[str, Any]
    ) -> dict[str, Any]:
        """Return a JSON object for the given schema. The backend validates it before use."""
