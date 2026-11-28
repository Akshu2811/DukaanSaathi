"""Replaceable interfaces for speech-to-text, text-to-speech and the LLM.

Business logic depends only on these interfaces, never on a vendor SDK.
The LLM interface returns data only: it is never given database access or tools.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

from app.core.languages import LanguageCode


class ProviderUnavailableError(RuntimeError):
    """The provider is not configured or cannot be reached. Callers fall back to typed input."""


@dataclass(frozen=True)
class Transcript:
    text: str
    language: LanguageCode | None
    confidence: float | None = None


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
