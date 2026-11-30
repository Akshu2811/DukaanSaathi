"""Builds the active providers from settings.

Bad provider configuration never stops the app from starting. An unknown provider, or
one that is not implemented yet, falls back to mock, and the reason is reported.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from app.core.config import Settings
from app.providers.base import LLMProvider, SpeechToTextProvider, TextToSpeechProvider
from app.providers.mock import MockLLM, MockSpeechToText, MockTextToSpeech
from app.providers.sarvam import SarvamLLM
from app.providers.sarvam_speech import SarvamSpeechToText
from app.providers.sarvam_tts import SarvamTextToSpeech

logger = logging.getLogger(__name__)

ProviderKind = Literal["stt", "tts", "llm"]

# Providers that are planned but not implemented yet.
PLANNED_PROVIDERS = frozenset({"sarvam"})

_STT_FACTORIES: dict[str, Callable[[Settings], SpeechToTextProvider]] = {
    "mock": lambda _settings: MockSpeechToText(),
    "sarvam": SarvamSpeechToText,  # milestone 2E-1: Saaras
}
_TTS_FACTORIES: dict[str, Callable[[Settings], TextToSpeechProvider]] = {
    "mock": lambda _settings: MockTextToSpeech(),
    "sarvam": SarvamTextToSpeech,  # milestone 2E-2: Bulbul v3
}
_LLM_FACTORIES: dict[str, Callable[[Settings], LLMProvider]] = {
    "mock": lambda _settings: MockLLM(),
    "sarvam": SarvamLLM,  # milestone 2D: extraction only
}


@dataclass(frozen=True)
class ProviderStatus:
    kind: ProviderKind
    requested: str
    active: str
    available: bool
    reason: str | None


@dataclass(frozen=True)
class Providers:
    stt: SpeechToTextProvider
    tts: TextToSpeechProvider
    llm: LLMProvider
    statuses: tuple[ProviderStatus, ...]


def _resolve[T: (SpeechToTextProvider, TextToSpeechProvider, LLMProvider)](
    kind: ProviderKind,
    requested: str,
    factories: dict[str, Callable[[Settings], T]],
    settings: Settings,
) -> tuple[T, ProviderStatus]:
    reason: str | None = None
    factory = factories.get(requested)
    if factory is None:
        if requested in PLANNED_PROVIDERS:
            reason = f"'{requested}' {kind} provider is not implemented yet; using mock."
        else:
            reason = f"Unknown {kind} provider '{requested}'; using mock."
        logger.warning(reason)
        factory = factories["mock"]

    provider = factory(settings)
    if not provider.available and requested != "mock" and reason is None:
        # Selected but not usable (for example, no API key): typed input and the rules work.
        reason = f"'{requested}' {kind} provider has no API key configured; using mock."
        logger.warning(reason)
        provider = factories["mock"](settings)
    status = ProviderStatus(
        kind=kind,
        requested=requested,
        active=provider.name,
        available=provider.available,
        reason=reason,
    )
    return provider, status


def build_providers(settings: Settings) -> Providers:
    stt, stt_status = _resolve("stt", settings.stt_provider, _STT_FACTORIES, settings)
    tts, tts_status = _resolve("tts", settings.tts_provider, _TTS_FACTORIES, settings)
    llm, llm_status = _resolve("llm", settings.llm_provider, _LLM_FACTORIES, settings)
    return Providers(stt=stt, tts=tts, llm=llm, statuses=(stt_status, tts_status, llm_status))
