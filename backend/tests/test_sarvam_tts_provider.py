"""Milestone 2E-2: the Bulbul v3 text-to-speech provider, with canned HTTP transports only.

No test reaches the network or spends credits.
"""

import asyncio
import base64
import json
import logging
import threading
import time
from pathlib import Path
from typing import Any

import pytest

from app.providers.base import ProviderUnavailableError
from app.providers.registry import build_providers
from app.providers.sarvam import LLM_POOL, ResponseTooLargeError, _read_until
from app.providers.sarvam_speech import STT_POOL
from app.providers.sarvam_tts import (
    MAX_RESPONSE_BYTES,
    TTS_POOL,
    TTS_URL,
    SarvamTextToSpeech,
    _TRANSPORT,
    parse_audio,
)
from tests.conftest import make_settings

KEY = "sk_test_tts_never_logged_321"
MP3 = b"ID3\x04\x00\x00\x00\x00\x00\x00" + b"\xff\xfb\x90\x00" + bytes(range(256)) * 4
MP3_B64 = base64.b64encode(MP3).decode()


def ok(audio_b64: str = MP3_B64) -> dict[str, Any]:
    return {"request_id": "r1", "audios": [audio_b64]}


class CannedTransport:
    def __init__(self, status: int = 200, body: Any = None, error: BaseException | None = None) -> None:
        self.status, self.body, self.error = status, ok() if body is None else body, error
        self.calls: list[dict[str, Any]] = []

    def __call__(self, url: str, headers: dict[str, str], body: bytes, timeout: float) -> tuple[int, bytes]:
        self.calls.append({"url": url, "headers": headers, "json": json.loads(body), "timeout": timeout})
        if self.error is not None:
            raise self.error
        return self.status, self.body if isinstance(self.body, bytes) else json.dumps(self.body).encode()


class StuckTransport:
    def __init__(self) -> None:
        self.release = threading.Event()
        self.started = 0
        self.lock = threading.Lock()

    def __call__(self, *_args: Any) -> tuple[int, bytes]:
        with self.lock:
            self.started += 1
        self.release.wait(10)
        return 200, json.dumps(ok()).encode()


def provider(tmp_path: Path, transport: Any, **settings: Any) -> SarvamTextToSpeech:
    return SarvamTextToSpeech(make_settings(tmp_path, sarvam_api_key=KEY, **settings), transport=transport)


def say(tts: SarvamTextToSpeech, text: str = "Total 500 rupees.", language: Any = "en") -> Any:
    return asyncio.run(tts.synthesize(text, language))


def wait_for_free(pool: Any) -> None:
    deadline = time.monotonic() + 5
    while pool.free_slots != pool.max_in_flight and time.monotonic() < deadline:
        time.sleep(0.01)
    assert pool.free_slots == pool.max_in_flight


# --- Request and success -------------------------------------------------------------------


def test_request_shape_and_mp3_result(tmp_path: Path) -> None:
    transport = CannedTransport()
    speech = say(provider(tmp_path, transport))
    assert speech.audio == MP3 and speech.mime_type == "audio/mpeg"
    call = transport.calls[0]
    assert call["url"] == TTS_URL == "https://api.sarvam.ai/text-to-speech"
    assert call["headers"] == {"Content-Type": "application/json", "api-subscription-key": KEY}
    assert call["timeout"] == 10.0
    assert call["json"] == {
        "text": "Total 500 rupees.",
        "language_code": "en-IN",
        "model": "bulbul:v4-flash",
        "speaker": "aparna_en_companion",
        "output_audio_codec": "mp3",
        "speech_sample_rate": 22050,
        "enable_preprocessing": True,
    }
    assert "target_language_code" not in call["json"]  # not in Sarvam's documented schema


@pytest.mark.parametrize(
    ("language", "code", "speaker"),
    [("en", "en-IN", "aparna_en_companion"), ("hi", "hi-IN", "aparna_hi_customer"),
     ("te", "te-IN", "kavitha_te_conversation")],
)
def test_language_and_persona_per_language(tmp_path: Path, language: str, code: str, speaker: str) -> None:
    transport = CannedTransport()
    tts = provider(tmp_path, transport)
    say(tts, "नमस्ते", language)
    sent = transport.calls[0]["json"]
    assert (sent["model"], sent["language_code"], sent["speaker"]) == ("bulbul:v4-flash", code, speaker)
    assert tts.speaker(language) == speaker  # type: ignore[arg-type]


def test_configured_personas_and_preprocessing(tmp_path: Path) -> None:
    transport = CannedTransport()
    tts = provider(tmp_path, transport, sarvam_tts_speaker_en="simran_en_customer",
                   sarvam_tts_speaker_hi="shubh_hi_customer", sarvam_tts_speaker_te="pooja_te_conversation",
                   sarvam_tts_preprocessing=False, sarvam_tts_timeout_seconds=4)
    for language in ("en", "hi", "te"):
        say(tts, "x", language)
    assert [c["json"]["speaker"] for c in transport.calls] == [
        "simran_en_customer", "shubh_hi_customer", "pooja_te_conversation"]
    assert all(c["json"]["enable_preprocessing"] is False and c["timeout"] == 4 for c in transport.calls)


@pytest.mark.parametrize(
    ("language", "speaker"),
    [("te", "aparna_hi_customer"), ("te", "aparna_en_companion"), ("hi", "kavitha_te_conversation"),
     ("en", "aparna_hi_customer"), ("en", "ishita"), ("te", "priya"), ("hi", "")],
)
def test_a_persona_of_another_language_is_refused_without_a_call(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, language: str, speaker: str
) -> None:
    transport = CannedTransport()
    tts = provider(tmp_path, transport, **{f"sarvam_tts_speaker_{language}": speaker})
    with pytest.raises(ProviderUnavailableError) as raised:
        say(tts, "x", language)
    assert raised.value.reason == "rejected" and transport.calls == []
    assert KEY not in caplog.text


@pytest.mark.parametrize(("language", "speaker"), [("en", "shubh_enhi_ads"), ("hi", "ishita_enhi_customer")])
def test_hindi_english_personas_fit_both_languages(tmp_path: Path, language: str, speaker: str) -> None:
    transport = CannedTransport()
    say(provider(tmp_path, transport, **{f"sarvam_tts_speaker_{language}": speaker}), "x", language)
    assert transport.calls[0]["json"]["speaker"] == speaker


def test_bulbul_v3_still_works_with_its_own_speaker_names(tmp_path: Path) -> None:
    transport = CannedTransport()
    tts = provider(tmp_path, transport, sarvam_tts_model="bulbul:v3", sarvam_tts_speaker_te="priya")
    say(tts, "x", "te")
    assert (transport.calls[0]["json"]["model"], transport.calls[0]["json"]["speaker"]) == ("bulbul:v3", "priya")


def test_no_key_means_no_call(tmp_path: Path) -> None:
    transport = CannedTransport()
    tts = SarvamTextToSpeech(make_settings(tmp_path, sarvam_api_key=None), transport=transport)
    assert tts.available is False
    with pytest.raises(ProviderUnavailableError) as raised:
        say(tts)
    assert raised.value.reason == "not_configured" and transport.calls == []


@pytest.mark.parametrize("text", ["", "   ", "x" * 2501])
def test_empty_or_too_long_text_is_refused_without_a_call(tmp_path: Path, text: str) -> None:
    transport = CannedTransport()
    with pytest.raises(ProviderUnavailableError) as raised:
        say(provider(tmp_path, transport), text)
    assert raised.value.reason == "rejected" and transport.calls == []


# --- HTTP errors ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("status", "code", "reason"),
    [
        (403, "invalid_api_key_error", "auth"),
        (401, "authentication_error", "auth"),
        (403, "unknown_error", "auth"),
        (429, "insufficient_quota_error", "quota"),  # Sarvam documents 429 "Quota Exceeded"
        (402, "insufficient_quota_error", "quota"),
        (429, "rate_limit_exceeded_error", "rate_limited"),
        (429, "unknown_error", "rate_limited"),
        (400, "invalid_request_error", "rejected"),
        (422, "unprocessable_entity_error", "rejected"),
        (500, "internal_server_error", "provider_error"),
        (503, "unknown_error", "provider_error"),
    ],
)
def test_http_errors_become_unavailable_with_a_reason(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, status: int, code: str, reason: str
) -> None:
    body = {"error": {"code": code, "message": f"details mentioning {KEY}", "request_id": "r"}}
    caplog.set_level(logging.DEBUG)
    with pytest.raises(ProviderUnavailableError) as raised:
        say(provider(tmp_path, CannedTransport(status=status, body=body)))
    assert raised.value.reason == reason
    assert KEY not in caplog.text and KEY not in str(raised.value)
    assert "details mentioning" not in caplog.text  # the provider's message is never logged


# --- Malformed answers ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "body",
    [
        b"not json",
        b'{"audios": ',  # truncated
        b"[]",
        {},  # no audios
        {"audios": []},
        {"audios": [MP3_B64, MP3_B64]},  # one text, one audio
        {"audios": [5]},
        {"audios": "abc"},
        {"audios": ["@@not-base64@@"]},
        {"audios": [""]},  # empty audio
        {"audios": [base64.b64encode(b"RIFF\x00\x00\x00\x00WAVEfmt " + bytes(64)).decode()]},  # WAV, not MP3
    ],
)
def test_unusable_answers_become_unavailable(tmp_path: Path, caplog: pytest.LogCaptureFixture, body: Any) -> None:
    caplog.set_level(logging.DEBUG)
    with pytest.raises(ProviderUnavailableError) as raised:
        say(provider(tmp_path, CannedTransport(body=body)))
    assert raised.value.reason == "malformed"
    assert MP3_B64[:40] not in caplog.text  # no audio in the logs


def test_parse_audio_accepts_a_bare_frame_sync() -> None:
    frame = b"\xff\xf3\x64\xc4" + bytes(100)
    assert parse_audio(json.dumps(ok(base64.b64encode(frame).decode())).encode()) == frame


def test_an_oversized_answer_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ProviderUnavailableError) as raised:
        say(provider(tmp_path, CannedTransport(error=ResponseTooLargeError("too large"))))
    assert raised.value.reason == "malformed"

    class Endless:
        def read(self, size: int) -> bytes:
            return b"x" * size

    with pytest.raises(ResponseTooLargeError):
        _read_until(Endless(), time.monotonic() + 5, max_bytes=50_000)
    # The real transport reads at most 4 MB of a speech answer (1 MB for the LLM and STT).
    assert _TRANSPORT.keywords == {"max_bytes": MAX_RESPONSE_BYTES} and MAX_RESPONSE_BYTES == 4_000_000


@pytest.mark.parametrize("error", [OSError("connection refused"), ConnectionResetError(), RuntimeError("boom")])
def test_connection_failures_become_unavailable(tmp_path: Path, error: Exception) -> None:
    with pytest.raises(ProviderUnavailableError) as raised:
        say(provider(tmp_path, CannedTransport(error=error)))
    assert raised.value.reason == "unreachable"


# --- Deadline, capacity and slots ----------------------------------------------------------


def test_deadline_is_respected(tmp_path: Path) -> None:
    stuck = StuckTransport()
    try:
        started = time.monotonic()
        with pytest.raises(ProviderUnavailableError) as raised:
            say(provider(tmp_path, stuck, sarvam_tts_timeout_seconds=0.3))
        assert time.monotonic() - started < 0.3 + 0.4
        assert raised.value.reason == "timeout"
    finally:
        stuck.release.set()
    wait_for_free(TTS_POOL)


def test_busy_pool_refuses_at_once_and_other_pools_stay_free(tmp_path: Path) -> None:
    for pool in (TTS_POOL, STT_POOL, LLM_POOL):
        wait_for_free(pool)
    stuck = StuckTransport()
    tts = provider(tmp_path, stuck, sarvam_tts_timeout_seconds=0.2)
    try:
        for _ in range(TTS_POOL.max_in_flight + 2):
            with pytest.raises(ProviderUnavailableError):
                say(tts)
        assert stuck.started == TTS_POOL.max_in_flight == 4
        started = time.monotonic()
        with pytest.raises(ProviderUnavailableError) as raised:
            say(tts)
        assert raised.value.reason == "busy" and time.monotonic() - started < 0.1
        assert STT_POOL.free_slots == 4 and LLM_POOL.free_slots == 4  # independent capacity
    finally:
        stuck.release.set()
    wait_for_free(TTS_POOL)
    assert say(provider(tmp_path, CannedTransport())).audio == MP3


def test_a_call_cancelled_while_queued_returns_its_slot(tmp_path: Path) -> None:
    wait_for_free(TTS_POOL)
    busy = threading.Event()
    running = threading.Barrier(TTS_POOL.max_in_flight + 1)

    def occupy() -> None:
        running.wait(5)
        busy.wait(10)

    blockers = [TTS_POOL.executor.submit(occupy) for _ in range(TTS_POOL.max_in_flight)]
    try:
        running.wait(5)
        queued = CannedTransport()
        with pytest.raises(ProviderUnavailableError) as raised:
            say(provider(tmp_path, queued, sarvam_tts_timeout_seconds=0.2))
        assert raised.value.reason == "timeout" and queued.calls == []
        assert TTS_POOL.free_slots == TTS_POOL.max_in_flight
    finally:
        busy.set()
        for blocker in blockers:
            blocker.result(5)
    assert say(provider(tmp_path, CannedTransport())).audio == MP3
    wait_for_free(TTS_POOL)
    with pytest.raises(ValueError):  # never released twice
        TTS_POOL.slots.release()


# --- Registry ------------------------------------------------------------------------------


def test_registry_uses_sarvam_tts_only_with_a_key(tmp_path: Path) -> None:
    with_key = build_providers(make_settings(tmp_path, tts_provider="sarvam", sarvam_api_key=KEY))
    assert isinstance(with_key.tts, SarvamTextToSpeech) and with_key.statuses[1].available
    without = build_providers(make_settings(tmp_path, tts_provider="sarvam", sarvam_api_key=None))
    assert without.tts.name == "mock" and "no API key" in (without.statuses[1].reason or "")
    default = build_providers(make_settings(tmp_path))
    assert default.tts.name == "mock" and default.statuses[1].reason is None  # mock by default
