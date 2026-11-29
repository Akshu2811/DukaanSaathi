"""Milestone 2E-1: the Saaras speech-to-text provider, with canned HTTP transports only.

No test reaches the network or spends credits.
"""

import asyncio
import json
import logging
import threading
import time
from pathlib import Path
from typing import Any

import pytest

from app.providers.base import ProviderUnavailableError
from app.providers.registry import build_providers
from app.providers.sarvam import LLM_POOL, SarvamLLM
from app.providers.sarvam_speech import (
    STT_POOL,
    STT_URL,
    SarvamSpeechToText,
    multipart,
    parse_transcript,
)
from tests.conftest import make_settings

KEY = "sk_test_speech_never_logged_456"
WEBM = b"\x1a\x45\xdf\xa3" + bytes(range(256)) * 8


class CannedTransport:
    """Records each request and returns a canned (status, body)."""

    def __init__(self, status: int = 200, body: Any = None, error: BaseException | None = None) -> None:
        self.status, self.body, self.error = status, body, error
        self.calls: list[dict[str, Any]] = []

    def __call__(self, url: str, headers: dict[str, str], body: bytes, timeout: float) -> tuple[int, bytes]:
        self.calls.append({"url": url, "headers": headers, "body": body, "timeout": timeout})
        if self.error is not None:
            raise self.error
        if self.body is None:
            raw = json.dumps({"request_id": "r1", "transcript": "Ramesh 500", "language_code": "en-IN"}).encode()
        else:
            raw = self.body if isinstance(self.body, bytes) else json.dumps(self.body).encode()
        return self.status, raw


class StuckTransport:
    """Blocks until released (or 10 s), like a call that never answers."""

    def __init__(self) -> None:
        self.release = threading.Event()
        self.started = 0
        self.lock = threading.Lock()

    def __call__(self, *_args: Any) -> tuple[int, bytes]:
        with self.lock:
            self.started += 1
        self.release.wait(10)
        return 200, json.dumps({"transcript": "late", "language_code": "en-IN"}).encode()


def provider(tmp_path: Path, transport: Any, **settings: Any) -> SarvamSpeechToText:
    return SarvamSpeechToText(make_settings(tmp_path, sarvam_api_key=KEY, **settings), transport=transport)


def run(stt: SarvamSpeechToText, language: Any = None, mime: str = "audio/webm") -> Any:
    return asyncio.run(stt.transcribe(WEBM, mime, language))


def form_fields(body: bytes) -> dict[str, bytes]:
    """Parse our own multipart body back into {field name: value} (file -> its bytes)."""
    boundary = body.split(b"\r\n", 1)[0]
    fields: dict[str, bytes] = {}
    for part in body.split(boundary)[1:-1]:
        head, _, value = part.strip(b"\r\n").partition(b"\r\n\r\n")
        name = head.split(b'name="', 1)[1].split(b'"', 1)[0].decode()
        fields[name] = value
        if name == "file":
            fields["file_head"] = head
    return fields


def wait_for_free(pool: Any) -> None:
    deadline = time.monotonic() + 5
    while pool.free_slots != pool.max_in_flight and time.monotonic() < deadline:
        time.sleep(0.01)
    assert pool.free_slots == pool.max_in_flight


# --- Request shape -----------------------------------------------------------------------


def test_request_shape(tmp_path: Path) -> None:
    transport = CannedTransport()
    run(provider(tmp_path, transport))
    call = transport.calls[0]
    assert call["url"] == STT_URL == "https://api.sarvam.ai/speech-to-text"
    assert call["headers"]["api-subscription-key"] == KEY  # the key travels only in the header
    assert call["headers"]["Content-Type"].startswith("multipart/form-data; boundary=")
    assert call["timeout"] == 15.0
    fields = form_fields(call["body"])
    assert fields["model"] == b"saaras:v4"
    assert fields["mode"] == b"transcribe"
    assert fields["language_code"] == b"unknown"  # detect the language
    assert fields["file"] == WEBM
    assert b'filename="speech.webm"' in fields["file_head"] and b"Content-Type: audio/webm" in fields["file_head"]
    assert KEY.encode() not in call["body"]


@pytest.mark.parametrize(("language", "code"), [("en", b"en-IN"), ("hi", b"hi-IN"), ("te", b"te-IN"), (None, b"unknown")])
def test_language_hints(tmp_path: Path, language: Any, code: bytes) -> None:
    transport = CannedTransport()
    run(provider(tmp_path, transport), language)
    assert form_fields(transport.calls[0]["body"])["language_code"] == code


@pytest.mark.parametrize(("mime", "extension"), [("audio/ogg", "ogg"), ("audio/mp4", "mp4"), ("audio/x-m4a", "m4a"),
                                                 ("audio/aac", "aac"), ("audio/mpeg", "mp3"), ("audio/wav", "wav")])
def test_each_format_is_named_for_sarvam(tmp_path: Path, mime: str, extension: str) -> None:
    transport = CannedTransport()
    run(provider(tmp_path, transport), mime=mime)
    head = form_fields(transport.calls[0]["body"])["file_head"]
    assert f'filename="speech.{extension}"'.encode() in head and f"Content-Type: {mime}".encode() in head


def test_configured_model_and_mode_are_used(tmp_path: Path) -> None:
    transport = CannedTransport()
    run(provider(tmp_path, transport, sarvam_stt_model="saaras:v3", sarvam_stt_mode="codemix"))
    fields = form_fields(transport.calls[0]["body"])
    assert (fields["model"], fields["mode"]) == (b"saaras:v3", b"codemix")


def test_translate_mode_cannot_be_configured(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        make_settings(tmp_path, sarvam_stt_mode="translate")  # it would answer in English


def test_multipart_boundary_never_appears_in_the_audio() -> None:
    body, content_type = multipart([("model", "saaras:v4")], "speech.webm", "audio/webm", WEBM)
    boundary = content_type.split("boundary=", 1)[1].encode()
    assert boundary not in WEBM and body.count(b"--" + boundary) == 3


# --- Responses -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("answer", "text", "language", "probability"),
    [
        ({"transcript": "रमेश 500 नकद", "language_code": "hi-IN", "language_probability": 0.97}, "रमेश 500 नकद", "hi", 0.97),
        ({"transcript": "రమేష్ 500", "language_code": "te-IN", "language_probability": 0.91}, "రమేష్ 500", "te", 0.91),
        ({"transcript": "Ramesh  paid\n500 ", "language_code": "en-IN"}, "Ramesh paid 500", "en", None),
        ({"transcript": "ரமேஷ்", "language_code": "ta-IN", "language_probability": 0.9}, "ரமேஷ்", None, None),  # not ours
        ({"transcript": "Ramesh", "language_code": None}, "Ramesh", None, None),
        ({"transcript": "Ramesh", "language_code": "en-IN", "language_probability": 7}, "Ramesh", "en", None),
        ({"transcript": "", "language_code": "en-IN"}, "", "en", None),  # the endpoint reports it
    ],
)
def test_answers_are_read(answer: dict, text: str, language: Any, probability: Any) -> None:
    result = parse_transcript(json.dumps({"request_id": "r", **answer}).encode())
    assert (result.text, result.language, result.language_probability) == (text, language, probability)


@pytest.mark.parametrize(
    ("status", "reason"),
    [(400, "rejected_audio"), (401, "auth"), (403, "auth"), (402, "quota"), (422, "rejected_audio"),
     (429, "rate_limited"), (500, "provider_error"), (503, "provider_error"), (504, "provider_error")],
)
def test_http_errors_become_unavailable_with_a_reason(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, status: int, reason: str
) -> None:
    body = {"error": {"message": f"bad things about {KEY}", "code": "some_error_code", "request_id": "r"}}
    caplog.set_level(logging.DEBUG)
    with pytest.raises(ProviderUnavailableError) as raised:
        run(provider(tmp_path, CannedTransport(status=status, body=body)))
    assert raised.value.reason == reason
    assert "some_error_code" in caplog.text  # the code is logged, not the provider's message
    assert KEY not in caplog.text and KEY not in str(raised.value)


@pytest.mark.parametrize(
    "raw",
    [b"not json", b"[]", b"{}", b'{"transcript": 5}', b'{"transcript": "x", "language_code": 3}',
     b'{"transcript": "trunc', b""],
)
def test_malformed_answers_become_unavailable(tmp_path: Path, raw: bytes) -> None:
    with pytest.raises(ProviderUnavailableError) as raised:
        run(provider(tmp_path, CannedTransport(body=raw)))
    assert raised.value.reason == "malformed"


@pytest.mark.parametrize("error", [OSError("down"), TimeoutError(), ValueError("x"), RuntimeError("boom")])
def test_transport_failures_become_unavailable(tmp_path: Path, error: Exception) -> None:
    with pytest.raises(ProviderUnavailableError) as raised:
        run(provider(tmp_path, CannedTransport(error=error)))
    assert raised.value.reason in ("unreachable", "timeout")


def test_no_key_means_no_call(tmp_path: Path) -> None:
    transport = CannedTransport()
    stt = SarvamSpeechToText(make_settings(tmp_path, sarvam_api_key=None), transport=transport)
    assert stt.available is False
    with pytest.raises(ProviderUnavailableError) as raised:
        run(stt)
    assert raised.value.reason == "not_configured" and transport.calls == []


def test_an_unknown_format_is_refused_without_a_call(tmp_path: Path) -> None:
    transport = CannedTransport()
    with pytest.raises(ProviderUnavailableError):
        run(provider(tmp_path, transport), mime="video/quicktime")
    assert transport.calls == []


# --- Deadline, capacity and slots ----------------------------------------------------------


def test_deadline_is_respected(tmp_path: Path) -> None:
    stuck = StuckTransport()
    try:
        started = time.monotonic()
        with pytest.raises(ProviderUnavailableError) as raised:
            run(provider(tmp_path, stuck, sarvam_stt_timeout_seconds=0.3))
        assert time.monotonic() - started < 0.3 + 0.4
        assert raised.value.reason == "timeout"
    finally:
        stuck.release.set()
    wait_for_free(STT_POOL)


def test_busy_pool_refuses_at_once_and_does_not_touch_the_llm_pool(tmp_path: Path) -> None:
    wait_for_free(STT_POOL)
    wait_for_free(LLM_POOL)
    stuck = StuckTransport()
    stt = provider(tmp_path, stuck, sarvam_stt_timeout_seconds=0.2)
    try:
        for _ in range(STT_POOL.max_in_flight + 3):
            with pytest.raises(ProviderUnavailableError):
                run(stt)
        assert stuck.started == STT_POOL.max_in_flight  # only 4 ever reached the network
        started = time.monotonic()
        with pytest.raises(ProviderUnavailableError) as raised:
            run(stt)
        assert raised.value.reason == "busy" and time.monotonic() - started < 0.1
        # Independent capacity: the LLM still has all of its slots while speech is stuck.
        assert LLM_POOL.free_slots == LLM_POOL.max_in_flight
        llm = SarvamLLM(make_settings(tmp_path, sarvam_api_key=KEY), transport=lambda *_: (
            200, json.dumps({"choices": [{"finish_reason": "stop", "message": {"content": '{"ok": 1}'}}]}).encode()))
        assert asyncio.run(llm.complete_json("s", "u", {"type": "object"})) == {"ok": 1}
    finally:
        stuck.release.set()
    wait_for_free(STT_POOL)  # every slot comes back once the stuck calls end
    assert run(provider(tmp_path, CannedTransport())).text == "Ramesh 500"


def test_a_call_cancelled_while_queued_returns_its_slot(tmp_path: Path) -> None:
    wait_for_free(STT_POOL)
    busy = threading.Event()
    running = threading.Barrier(STT_POOL.max_in_flight + 1)

    def occupy() -> None:
        running.wait(5)
        busy.wait(10)

    blockers = [STT_POOL.executor.submit(occupy) for _ in range(STT_POOL.max_in_flight)]
    try:
        running.wait(5)
        queued = CannedTransport()
        with pytest.raises(ProviderUnavailableError) as raised:
            run(provider(tmp_path, queued, sarvam_stt_timeout_seconds=0.2))
        assert raised.value.reason == "timeout"
        assert queued.calls == []  # cancelled before it started
        assert STT_POOL.free_slots == STT_POOL.max_in_flight  # and its slot is back at once
    finally:
        busy.set()
        for blocker in blockers:
            blocker.result(5)
    assert run(provider(tmp_path, CannedTransport())).text == "Ramesh 500"  # the slot is usable
    wait_for_free(STT_POOL)
    with pytest.raises(ValueError):  # never released twice: the bounded semaphore is at its cap
        STT_POOL.slots.release()


# --- Registry ------------------------------------------------------------------------------


def test_registry_uses_sarvam_stt_only_with_a_key(tmp_path: Path) -> None:
    with_key = build_providers(make_settings(tmp_path, stt_provider="sarvam", sarvam_api_key=KEY))
    assert isinstance(with_key.stt, SarvamSpeechToText) and with_key.statuses[0].available
    without = build_providers(make_settings(tmp_path, stt_provider="sarvam", sarvam_api_key=None))
    assert without.stt.name == "mock" and "no API key" in (without.statuses[0].reason or "")
    placeholder = build_providers(make_settings(tmp_path, stt_provider="sarvam", sarvam_api_key="paste_your_sarvam_api_key_here"))
    assert placeholder.stt.name == "mock"
