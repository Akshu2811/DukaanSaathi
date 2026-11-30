import asyncio
from pathlib import Path

import pytest

from app.providers import registry
from app.providers.base import ProviderUnavailableError
from app.providers.registry import build_providers
from tests.conftest import make_settings


def test_defaults_are_mock_and_unavailable(tmp_path: Path) -> None:
    providers = build_providers(make_settings(tmp_path))
    for status in providers.statuses:
        assert status.active == "mock"
        assert status.available is False
        assert status.reason is None


def test_planned_provider_falls_back_to_mock(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Since 2E-2 every kind has a Sarvam provider; a planned-but-missing one still falls back.
    monkeypatch.delitem(registry._TTS_FACTORIES, "sarvam")
    providers = build_providers(
        make_settings(tmp_path, tts_provider="Sarvam", sarvam_api_key="test-key")
    )
    tts = providers.statuses[1]
    assert tts.requested == "sarvam"
    assert tts.active == "mock"
    assert tts.reason is not None and "not implemented" in tts.reason


def test_unknown_provider_falls_back_to_mock(tmp_path: Path) -> None:
    providers = build_providers(make_settings(tmp_path, llm_provider="does-not-exist"))
    llm = providers.statuses[2]
    assert llm.active == "mock"
    assert llm.reason is not None and "Unknown" in llm.reason


def test_mock_providers_never_fabricate_output(tmp_path: Path) -> None:
    providers = build_providers(make_settings(tmp_path))
    with pytest.raises(ProviderUnavailableError):
        asyncio.run(providers.stt.transcribe(b"audio", "audio/webm"))
    with pytest.raises(ProviderUnavailableError):
        asyncio.run(providers.tts.synthesize("namaste", "hi"))
    with pytest.raises(ProviderUnavailableError):
        asyncio.run(providers.llm.complete_json("system", "user", {"type": "object"}))
