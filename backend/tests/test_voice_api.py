"""Milestone 2E-1: POST /api/voice/transcriptions.

Every test uses a fake speech provider or a canned HTTP transport: no network, no credits.
The endpoint only turns audio into text for review. It never stores anything, never calls
the assistant and never touches the ledger.
"""

import asyncio
import dataclasses
import json
import logging
import threading
import time
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.languages import LanguageCode
from app.modules.voice.audio import MAX_AUDIO_BYTES
from app.modules.voice.limits import RateLimiter
from app.providers.base import ProviderUnavailableError, SpeechToTextProvider, Transcript
from app.providers.sarvam_speech import STT_POOL, SarvamSpeechToText
from tests.api import TOKENS
from tests.assistant_helpers import register_with_aliases

URL = "/api/voice/transcriptions"
KEY = "sk_test_voice_never_logged_789"
PAD = bytes(range(256)) * 8  # 2 KB of "audio" after each signature

SAMPLES = {
    "audio/webm": b"\x1a\x45\xdf\xa3" + PAD,
    "audio/ogg": b"OggS" + PAD,
    "audio/mp4": b"\x00\x00\x00\x20ftypM4A " + PAD,
    "audio/x-m4a": b"\x00\x00\x00\x20ftypM4A " + PAD,
    "audio/aac": b"\xff\xf1\x50\x80" + PAD,
    "audio/mpeg": b"ID3\x04\x00" + PAD,
    "audio/wav": b"RIFF\x00\x10\x00\x00WAVEfmt " + PAD,
}
WEBM = SAMPLES["audio/webm"]


class FakeSTT(SpeechToTextProvider):
    name = "fake"

    def __init__(self, result: Transcript | None = None, error: str | None = None) -> None:
        self.result = result or Transcript(text="Ramesh 500 cash", language="en", language_probability=0.98)
        self.error = error
        self.calls: list[tuple[bytes, str, LanguageCode | None]] = []

    @property
    def available(self) -> bool:
        return True

    async def transcribe(self, audio: bytes, mime_type: str, language: LanguageCode | None = None) -> Transcript:
        self.calls.append((audio, mime_type, language))
        if self.error is not None:
            raise ProviderUnavailableError("down", reason=self.error)
        return self.result


def use_stt(app: FastAPI, stt: SpeechToTextProvider) -> None:
    app.state.providers = dataclasses.replace(app.state.providers, stt=stt)


def post(client: TestClient, body: Any = WEBM, content_type: str | None = "audio/webm;codecs=opus", **params: Any) -> Any:
    headers = {"Content-Type": content_type} if content_type is not None else {}
    return client.post(URL, content=body, headers=headers, params=params)


def error_of(response: Any) -> dict[str, Any]:
    return response.json()["error"]


ALL_TABLES = ("shops", "customers", "customer_aliases", "transactions", "pending_actions",
              "conversations", "conversation_turns")


def snapshot(db: Session) -> dict[str, list[tuple[Any, ...]]]:
    try:
        return {t: [tuple(r) for r in db.execute(text(f"SELECT * FROM {t} ORDER BY id"))] for t in ALL_TABLES}
    finally:
        db.rollback()


@pytest.fixture
def fake(app: FastAPI) -> FakeSTT:
    stt = FakeSTT()
    use_stt(app, stt)
    return stt


# --- Success -------------------------------------------------------------------------------


def test_a_recording_becomes_text_for_review(client: TestClient, fake: FakeSTT) -> None:
    response = post(client)
    assert response.status_code == 200, response.text
    assert response.json() == {"text": "Ramesh 500 cash", "language": "en", "language_probability": 0.98}
    audio, mime, language = fake.calls[0]
    assert audio == WEBM and mime == "audio/webm" and language is None  # codecs parameter dropped; detect


@pytest.mark.parametrize("language", ["en", "hi", "te"])
def test_language_hints_are_passed_on(client: TestClient, fake: FakeSTT, language: str) -> None:
    assert post(client, language=language).status_code == 200
    assert fake.calls[0][2] == language


@pytest.mark.parametrize(
    "result",
    [
        Transcript(text="रमेश ने 500 नकद दिए", language="hi", language_probability=0.95),
        Transcript(text="రమేష్ 500 నగదు ఇచ్చాడు", language="te", language_probability=0.9),
        Transcript(text="Ramesh ko 500 ka saaman diya", language="hi", language_probability=None),  # code-mixed
        Transcript(text="ரமேஷ்", language=None, language_probability=None),  # not te / hi / en
    ],
)
def test_detected_languages_are_reported(client: TestClient, app: FastAPI, result: Transcript) -> None:
    use_stt(app, FakeSTT(result))
    body = post(client).json()
    assert (body["text"], body["language"], body["language_probability"]) == (
        result.text, result.language, result.language_probability)


def test_an_unsupported_language_hint_is_refused(client: TestClient, fake: FakeSTT) -> None:
    assert post(client, language="ta").status_code == 422
    assert fake.calls == []


@pytest.mark.parametrize("media", list(SAMPLES))
def test_every_allowed_format_is_accepted(client: TestClient, fake: FakeSTT, media: str) -> None:
    assert post(client, SAMPLES[media], media).status_code == 200
    assert fake.calls[0][1] == media


@pytest.mark.parametrize(("declared", "media"), [("audio/x-wav", "audio/wav"), ("audio/wave", "audio/wav"),
                                                 ("AUDIO/MP3", "audio/mpeg"), ("audio/ogg; codecs=opus", "audio/ogg")])
def test_other_names_for_allowed_formats(client: TestClient, fake: FakeSTT, declared: str, media: str) -> None:
    assert post(client, SAMPLES[media], declared).status_code == 200
    assert fake.calls[0][1] == media


# --- Rejected uploads (the provider is never called) ---------------------------------------


@pytest.mark.parametrize("content_type", [None, "text/plain", "application/octet-stream", "video/webm",
                                          "audio/flac", "multipart/form-data; boundary=x"])
def test_unsupported_types_are_refused(client: TestClient, fake: FakeSTT, content_type: str | None) -> None:
    response = post(client, WEBM, content_type)
    assert response.status_code == 415
    assert error_of(response)["code"] == "AUDIO_FORMAT_UNSUPPORTED"
    assert "audio/webm" in error_of(response)["details"]["allowed"]
    assert fake.calls == []


@pytest.mark.parametrize("body", [b"", b"\x1a\x45\xdf\xa3", b"\x1a\x45\xdf\xa3" + bytes(1000)])
def test_empty_or_tiny_recordings_are_refused(client: TestClient, fake: FakeSTT, body: bytes) -> None:
    response = post(client, body)
    assert response.status_code == 422 and error_of(response)["code"] == "AUDIO_EMPTY"
    assert fake.calls == []


@pytest.mark.parametrize(("body", "content_type"), [(SAMPLES["audio/wav"], "audio/webm"), (SAMPLES["audio/webm"], "audio/mp4"),
                                                    (b"hello world " * 200, "audio/ogg"), (SAMPLES["audio/mpeg"], "audio/aac")])
def test_a_mismatched_signature_is_refused(client: TestClient, fake: FakeSTT, body: bytes, content_type: str) -> None:
    response = post(client, body, content_type)
    assert response.status_code == 422 and error_of(response)["code"] == "AUDIO_MALFORMED"
    assert fake.calls == []


def test_an_oversized_upload_is_refused_by_its_declared_length(client: TestClient, fake: FakeSTT) -> None:
    response = post(client, WEBM + bytes(MAX_AUDIO_BYTES))
    assert response.status_code == 413 and error_of(response)["code"] == "AUDIO_TOO_LARGE"
    assert error_of(response)["details"]["max_bytes"] == MAX_AUDIO_BYTES == 2 * 1024 * 1024
    assert fake.calls == []


def test_an_oversized_streamed_upload_is_cut_off(client: TestClient, fake: FakeSTT) -> None:
    sent = {"chunks": 0}

    def chunks() -> Iterator[bytes]:  # no Content-Length: chunked transfer
        yield WEBM
        for _ in range(64):
            sent["chunks"] += 1
            yield bytes(64 * 1024)

    response = post(client, chunks())
    assert response.status_code == 413 and error_of(response)["code"] == "AUDIO_TOO_LARGE"
    assert fake.calls == []


def test_exactly_the_limit_is_accepted(client: TestClient, fake: FakeSTT) -> None:
    body = WEBM + bytes(MAX_AUDIO_BYTES - len(WEBM))
    assert post(client, body).status_code == 200


# --- Provider failures ---------------------------------------------------------------------


def test_without_a_configured_provider_voice_is_unavailable(client: TestClient) -> None:
    response = post(client)  # the test app uses the mock provider: no key
    assert response.status_code == 503
    assert error_of(response)["code"] == "VOICE_UNAVAILABLE"
    assert error_of(response)["details"] == {"reason": "not_configured"}


@pytest.mark.parametrize("reason", ["timeout", "busy", "quota", "auth", "rate_limited", "provider_error",
                                    "malformed", "unreachable", "unavailable"])
def test_provider_failures_are_reported_as_unavailable(client: TestClient, app: FastAPI, reason: str) -> None:
    use_stt(app, FakeSTT(error=reason))
    response = post(client)
    assert response.status_code == 503
    assert error_of(response) == {
        "code": "VOICE_UNAVAILABLE",
        "message": "Speech recognition is not available right now. Type the message instead.",
        "details": {"reason": reason},
    }


def test_audio_the_provider_cannot_read_is_reported(client: TestClient, app: FastAPI) -> None:
    use_stt(app, FakeSTT(error="rejected_audio"))
    response = post(client)
    assert response.status_code == 422 and error_of(response)["code"] == "AUDIO_REJECTED"


@pytest.mark.parametrize("text", ["", "   "])
def test_nothing_heard(client: TestClient, app: FastAPI, text: str) -> None:
    use_stt(app, FakeSTT(Transcript(text=text, language="en")))
    response = post(client)
    assert response.status_code == 422 and error_of(response)["code"] == "NOTHING_HEARD"


# --- The real provider behind the endpoint (canned HTTP) -----------------------------------


def sarvam_stt(app: FastAPI, transport: Any, **settings: Any) -> SarvamSpeechToText:
    stt = SarvamSpeechToText(
        app.state.settings.model_copy(update={"sarvam_api_key": KEY, **settings}), transport=transport
    )
    use_stt(app, stt)
    return stt


@pytest.mark.parametrize(
    ("status", "body", "http", "code", "reason"),
    [
        (200, {"request_id": "r", "transcript": "Suresh 300 UPI", "language_code": "en-IN"}, 200, None, None),
        (400, {"error": {"code": "invalid_request_error", "message": "bad audio"}}, 422, "AUDIO_REJECTED", "rejected_audio"),
        (402, {"error": {"code": "insufficient_quota_error", "message": "no credits"}}, 503, "VOICE_UNAVAILABLE", "quota"),
        (403, {"error": {"code": "invalid_api_key_error", "message": "bad key"}}, 503, "VOICE_UNAVAILABLE", "auth"),
        (429, {"error": {"code": "rate_limit_exceeded_error", "message": "slow"}}, 503, "VOICE_UNAVAILABLE", "rate_limited"),
        (500, {"error": {"code": "internal_server_error", "message": "oops"}}, 503, "VOICE_UNAVAILABLE", "provider_error"),
        (503, b"<html>down</html>", 503, "VOICE_UNAVAILABLE", "provider_error"),
        (200, b'{"transcript": ', 503, "VOICE_UNAVAILABLE", "malformed"),
    ],
)
def test_sarvam_answers_through_the_endpoint(
    client: TestClient, app: FastAPI, caplog: pytest.LogCaptureFixture,
    status: int, body: Any, http: int, code: str | None, reason: str | None,
) -> None:
    raw = body if isinstance(body, bytes) else json.dumps(body).encode()
    caplog.set_level(logging.DEBUG)
    sarvam_stt(app, lambda *_: (status, raw))
    response = post(client)
    assert response.status_code == http, response.text
    if code is not None:
        assert error_of(response)["code"] == code and error_of(response)["details"]["reason"] == reason
    else:
        assert response.json()["text"] == "Suresh 300 UPI"
    # The key never reaches the response, its headers or the logs; nor does the transcript.
    assert KEY not in response.text and KEY not in str(response.headers)
    assert KEY not in caplog.text and "Suresh 300 UPI" not in caplog.text


def test_a_stuck_provider_is_abandoned_at_the_deadline(client: TestClient, app: FastAPI) -> None:
    release = threading.Event()
    sarvam_stt(app, lambda *_: (release.wait(10), (200, b"{}"))[1], sarvam_stt_timeout_seconds=0.3)
    try:
        started = time.monotonic()
        response = post(client)
        assert time.monotonic() - started < 0.3 + 1.0
        assert response.status_code == 503 and error_of(response)["details"]["reason"] == "timeout"
    finally:
        release.set()
    deadline = time.monotonic() + 5
    while STT_POOL.free_slots != STT_POOL.max_in_flight and time.monotonic() < deadline:
        time.sleep(0.01)
    assert STT_POOL.free_slots == STT_POOL.max_in_flight


# --- Safety: nothing is stored, no lock is held --------------------------------------------


def test_transcription_never_writes_anything(client: TestClient, app: FastAPI, db: Session) -> None:
    register_with_aliases(client, "Ramesh", "Kumar")
    use_stt(app, FakeSTT(Transcript(text="Ramesh bought goods for 500, yes confirm", language="en")))
    before = snapshot(db)
    for _ in range(3):
        assert post(client).status_code == 200
    post(client, b"")  # and rejected uploads
    post(client, WEBM, "text/plain")
    assert snapshot(db) == before  # no customer, transaction, pending action or chat turn


def test_no_database_lock_is_held_while_sarvam_is_waited_for(client: TestClient, app: FastAPI) -> None:
    release = threading.Event()
    sarvam_stt(app, lambda *_: (release.wait(5), (200, json.dumps({"transcript": "ok", "language_code": "en-IN"}).encode()))[1],
               sarvam_stt_timeout_seconds=3.0)
    result: dict[str, Any] = {}

    def transcribe() -> None:
        result["response"] = post(client)

    worker = threading.Thread(target=transcribe)
    worker.start()
    time.sleep(0.5)  # the transcription is now waiting on the provider
    started = time.monotonic()
    written = client.post("/api/customers", json={"first_name": "Suresh", "last_name": "Rao"})
    took = time.monotonic() - started
    release.set()
    worker.join(10)
    assert written.status_code == 201 and took < 1.0  # a write goes through at once
    assert result["response"].status_code == 200


def test_a_dropped_upload_fails_quietly(app: FastAPI, client: TestClient, db: Session, fake: FakeSTT,
                                        caplog: pytest.LogCaptureFixture) -> None:
    """The client disconnects mid-upload (a phone losing signal). Driven through the real ASGI
    app, so Starlette raises its own ClientDisconnect from the request stream."""
    before = snapshot(db)
    messages = [
        {"type": "http.request", "body": WEBM, "more_body": True},  # part of the recording...
        {"type": "http.disconnect"},  # ...then the connection drops
    ]
    sent: list[dict[str, Any]] = []

    async def receive() -> dict[str, Any]:
        return messages.pop(0) if messages else {"type": "http.disconnect"}

    async def send(message: dict[str, Any]) -> None:
        sent.append(message)

    scope = {
        "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "POST",
        "scheme": "http", "path": URL, "raw_path": URL.encode(), "root_path": "", "query_string": b"",
        "headers": [(b"host", b"testserver"), (b"content-type", b"audio/webm;codecs=opus"),
                    (b"content-length", b"100000"), (b"cookie", f"ds_session={TOKENS[1]}".encode())],
        "client": ("127.0.0.1", 50000), "server": ("testserver", 80),
    }
    caplog.set_level(logging.DEBUG)
    asyncio.run(app(scope, receive, send))

    start = next(m for m in sent if m["type"] == "http.response.start")
    body = b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body")
    assert start["status"] == 400
    assert json.loads(body)["error"]["code"] == "AUDIO_INCOMPLETE"
    assert fake.calls == []  # nothing reached Sarvam
    assert not [r for r in caplog.records if r.levelno >= logging.ERROR]  # no traceback
    assert "ClientDisconnect" not in caplog.text
    assert snapshot(db) == before  # nothing stored


# --- Rate limit ----------------------------------------------------------------------------


def test_the_rate_limit_applies_per_shop(client: TestClient, app: FastAPI, fake: FakeSTT) -> None:
    app.state.stt_limiter = RateLimiter(2)
    assert post(client).status_code == 200
    post(client, b"")  # a rejected upload does not count: it never reaches Sarvam
    assert post(client).status_code == 200
    response = post(client)
    assert response.status_code == 429 and error_of(response)["code"] == "VOICE_RATE_LIMITED"
    assert 1 <= error_of(response)["details"]["retry_after_seconds"] <= 60
    assert len(fake.calls) == 2


def test_rate_limiter_window_and_keys() -> None:
    now = {"t": 1000.0}
    limiter = RateLimiter(2, window_seconds=60, clock=lambda: now["t"])
    assert limiter.acquire(1) is None and limiter.acquire(1) is None
    assert limiter.acquire(1) == 60
    assert limiter.acquire(2) is None  # another shop has its own allowance
    now["t"] += 30
    assert limiter.acquire(1) == 30
    now["t"] += 30.5
    assert limiter.acquire(1) is None  # the oldest request left the window


def test_rate_limit_setting_default(app: FastAPI) -> None:
    assert app.state.settings.voice_stt_requests_per_minute == 20
    assert app.state.stt_limiter.limit == 20
