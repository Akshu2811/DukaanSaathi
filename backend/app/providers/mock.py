"""Default providers that need no API keys.

They report themselves as unavailable and refuse to fabricate output, so the app works
through typed input (and the rule-based parser from Phase 2) instead of invented results.
"""

from typing import Any

from app.core.languages import LanguageCode
from app.providers.base import (
    LLMProvider,
    ProviderUnavailableError,
    SpeechToTextProvider,
    SynthesizedSpeech,
    TextToSpeechProvider,
    Transcript,
)


class MockSpeechToText(SpeechToTextProvider):
    name = "mock"

    @property
    def available(self) -> bool:
        return False

    async def transcribe(
        self, audio: bytes, mime_type: str, language: LanguageCode | None = None
    ) -> Transcript:
        raise ProviderUnavailableError("Speech recognition is not configured. Use typed input.")


class MockTextToSpeech(TextToSpeechProvider):
    name = "mock"

    @property
    def available(self) -> bool:
        return False

    async def synthesize(self, text: str, language: LanguageCode) -> SynthesizedSpeech:
        raise ProviderUnavailableError("Speech output is not configured. Showing text only.")


class MockLLM(LLMProvider):
    name = "mock"

    @property
    def available(self) -> bool:
        return False

    async def complete_json(
        self, system_prompt: str, user_message: str, json_schema: dict[str, Any]
    ) -> dict[str, Any]:
        raise ProviderUnavailableError("No LLM is configured. Use the rule-based parser.")
