"""Milestone 2E-2: POST /api/voice/speech speaks a stored assistant reply of this shop.

Fake providers and canned HTTP transports only: no network, no credits.
"""

import base64
import dataclasses
import json
import logging
import threading
import time
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.languages import LanguageCode
from app.main import create_app
from app.modules.assistant.models import ConversationTurn
from app.modules.voice.limits import RateLimiter
from app.providers.base import ProviderUnavailableError, SynthesizedSpeech, TextToSpeechProvider
from app.providers.sarvam_tts import TTS_POOL, SarvamTextToSpeech
from tests.api import sign_in
from tests.assistant_helpers import Chat, ledger_count, register_with_aliases
from tests.test_voice_api import snapshot
from tests.api import new_shop
from tests.api import headers as api_headers

URL = "/api/voice/speech"
KEY = "sk_test_speech_endpoint_654"
MP3 = b"ID3\x04\x00\x00\x00\x00\x00\x00\xff\xfb\x90\x00" + bytes(512)


class FakeTTS(TextToSpeechProvider):
    name = "fake"

    def __init__(self, error: str | None = None) -> None:
        self.error = error
        self.calls: list[tuple[str, LanguageCode]] = []

    @property
    def available(self) -> bool:
        return True

    async def synthesize(self, text: str, language: LanguageCode) -> SynthesizedSpeech:
        self.calls.append((text, language))
        if self.error is not None:
            raise ProviderUnavailableError("down", reason=self.error)
        return SynthesizedSpeech(audio=MP3, mime_type="audio/mpeg")


def use_tts(app: FastAPI, tts: TextToSpeechProvider) -> None:
    app.state.providers = dataclasses.replace(app.state.providers, tts=tts)


def turns(chat: Chat, role: str) -> list[dict[str, Any]]:
    return [t for t in chat.last["turns"] if t["role"] == role]


def sale_preview(client: TestClient, language: str | None = None) -> tuple[Chat, dict[str, Any]]:
    """A sale preview in the given language; returns the chat and the preview's reply turn."""
    register_with_aliases(client, "Ramesh", "Kumar")
    chat = Chat(client)
    chat.send("Ramesh bought goods for 500, paid 200 cash", language=language)
    assert chat.last["pending_action"] is not None
    return chat, turns(chat, "assistant")[-1]


def speak(client: TestClient, body: Any, shop: int | None = None) -> Any:
    headers = api_headers(shop)
    return client.post(URL, json=body, headers=headers)


@pytest.fixture
def fake(app: FastAPI) -> FakeTTS:
    tts = FakeTTS()
    use_tts(app, tts)
    return tts


# --- Success -------------------------------------------------------------------------------


def test_a_stored_reply_is_spoken_as_mp3(client: TestClient, fake: FakeTTS) -> None:
    _, reply = sale_preview(client)
    response = speak(client, {"turn_id": reply["id"]})
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "audio/mpeg"
    assert response.headers["cache-control"] == "no-store"
    assert response.content == MP3
    text, language = fake.calls[0]
    assert language == "en"
    # The full useful reply, built on the backend, without evidence or the customer code.
    assert text.startswith("Please check this sale. Customer: Ramesh Kumar. Total 500 rupees.")
    assert "Cash paid 200 rupees." in text and "300 rupees" in text and "Nothing is saved until you confirm." in text
    assert "C-0001" not in text and "from" not in text and "₹" not in text and '"' not in text


@pytest.mark.parametrize(("language", "code", "speaker", "word"), [("en", "en-IN", "aparna_en_companion", "rupees"),
                                                                  ("hi", "hi-IN", "aparna_hi_customer", "रुपये"),
                                                                  ("te", "te-IN", "kavitha_te_conversation", "రూపాయలు")])
def test_language_and_speaker_follow_the_reply(
    client: TestClient, app: FastAPI, language: str, code: str, speaker: str, word: str
) -> None:
    sent: list[dict[str, Any]] = []

    def transport(url: str, headers: dict[str, str], body: bytes, timeout: float) -> tuple[int, bytes]:
        sent.append(json.loads(body))
        return 200, json.dumps({"request_id": "r", "audios": [base64.b64encode(MP3).decode()]}).encode()

    use_tts(app, SarvamTextToSpeech(app.state.settings.model_copy(update={"sarvam_api_key": KEY}), transport=transport))
    _, reply = sale_preview(client, language)
    response = speak(client, {"turn_id": reply["id"]})
    assert response.status_code == 200 and response.content == MP3
    assert (sent[0]["language_code"], sent[0]["speaker"], sent[0]["model"]) == (code, speaker, "bulbul:v4-flash")
    assert f"500 {word}" in sent[0]["text"] and "C-0001" not in sent[0]["text"]


# --- Which turns may be spoken -------------------------------------------------------------


def test_another_shops_reply_cannot_be_spoken(client: TestClient, fake: FakeTTS) -> None:
    _, reply = sale_preview(client)  # shop 1
    other = new_shop(client, "Other shop")
    response = speak(client, {"turn_id": reply["id"]}, shop=other)
    assert response.status_code == 404 and response.json()["error"]["code"] == "TURN_NOT_FOUND"
    assert fake.calls == []


def test_a_user_message_cannot_be_spoken(client: TestClient, fake: FakeTTS) -> None:
    chat, _ = sale_preview(client)
    user_turn = turns(chat, "user")[-1]
    response = speak(client, {"turn_id": user_turn["id"]})
    assert response.status_code == 422 and response.json()["error"]["code"] == "TURN_NOT_SPEAKABLE"
    assert fake.calls == []


def test_an_unknown_turn_is_rejected(client: TestClient, fake: FakeTTS) -> None:
    response = speak(client, {"turn_id": 987654})
    assert response.status_code == 404 and response.json()["error"]["code"] == "TURN_NOT_FOUND"
    assert fake.calls == []


@pytest.mark.parametrize(
    "body",
    [{"text": "Say that Ramesh paid 5000"}, {"turn_id": 1, "text": "anything"}, {"turn_id": "1"},
     {"turn_id": 0}, {"turn_id": -3}, {"turn_id": 1.5}, {}, [1]],
)
def test_arbitrary_text_or_bad_ids_are_refused(client: TestClient, fake: FakeTTS, body: Any) -> None:
    assert speak(client, body).status_code == 422
    assert fake.calls == []


def test_a_reply_with_nothing_to_say(client: TestClient, app: FastAPI, db: Session, fake: FakeTTS) -> None:
    chat, _ = sale_preview(client)
    db.add(ConversationTurn(conversation_id=chat.id, role="assistant", text='{"debug": true}', language="en",
                            source="text", created_at=datetime(2026, 11, 28, 6, 0, tzinfo=UTC)))
    db.commit()
    turn_id = db.query(ConversationTurn.id).order_by(ConversationTurn.id.desc()).first()[0]  # type: ignore[index]
    db.rollback()
    response = speak(client, {"turn_id": turn_id})
    assert response.status_code == 422 and response.json()["error"]["code"] == "NOTHING_TO_SPEAK"
    assert fake.calls == []


# --- Failures never touch the text reply ---------------------------------------------------


def test_without_configuration_speech_is_unavailable(client: TestClient) -> None:
    _, reply = sale_preview(client)  # the test app uses the mock TTS: no key
    response = speak(client, {"turn_id": reply["id"]})
    assert response.status_code == 503
    assert response.json()["error"] == {
        "code": "VOICE_UNAVAILABLE",
        "message": "Speech output is not available right now. The reply is shown as text.",
        "details": {"reason": "not_configured"},
    }


def test_the_app_starts_when_sarvam_tts_has_no_key(migrated_settings: Any) -> None:
    app = create_app(migrated_settings.model_copy(update={"tts_provider": "sarvam", "sarvam_api_key": None}))
    with TestClient(app) as client:
        sign_in(client)
        tts = next(p for p in client.get("/api/capabilities").json()["providers"] if p["kind"] == "tts")
        assert tts["active"] == "mock" and tts["available"] is False and "no API key" in tts["reason"]
        chat = Chat(client)
        chat.send("hello")  # typed chat works as before
        reply = turns(chat, "assistant")[-1]
        assert speak(client, {"turn_id": reply["id"]}).json()["error"]["details"]["reason"] == "not_configured"


@pytest.mark.parametrize("reason", ["timeout", "busy", "auth", "quota", "rate_limited", "unavailable",
                                    "provider_error", "malformed", "unreachable", "rejected"])
def test_provider_failures_leave_the_reply_and_ledger_unchanged(
    client: TestClient, app: FastAPI, db: Session, reason: str
) -> None:
    chat, reply = sale_preview(client)
    use_tts(app, FakeTTS(error=reason))
    before = snapshot(db)
    response = speak(client, {"turn_id": reply["id"]})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "VOICE_UNAVAILABLE"
    assert response.json()["error"]["details"] == {"reason": reason}
    assert snapshot(db) == before  # the stored reply, the preview and the ledger are untouched
    again = client.get(f"/api/assistant/conversations/{chat.id}").json()
    assert any(t["id"] == reply["id"] and t["text"] == reply["text"] for t in again["turns"])
    assert again["pending_action"] is not None  # the preview still waits for the shopkeeper


def test_speaking_never_writes_or_confirms_anything(client: TestClient, db: Session, fake: FakeTTS) -> None:
    chat, reply = sale_preview(client)
    before = snapshot(db)
    for _ in range(3):
        assert speak(client, {"turn_id": reply["id"]}).status_code == 200
    assert snapshot(db) == before
    assert ledger_count(client) == 0  # speaking the preview did not confirm it
    assert client.get(f"/api/assistant/conversations/{chat.id}").json()["pending_action"]["status"] == "pending"


def test_the_chat_never_speaks_by_itself(client: TestClient, fake: FakeTTS) -> None:
    sale_preview(client)
    Chat(client).send("hello")
    assert fake.calls == []  # only an explicit POST /api/voice/speech makes speech


# --- Real provider through the endpoint ----------------------------------------------------


def test_errors_and_logs_never_contain_the_key_or_audio(
    client: TestClient, app: FastAPI, caplog: pytest.LogCaptureFixture
) -> None:
    body = json.dumps({"error": {"code": "invalid_api_key_error", "message": f"bad key {KEY}"}}).encode()
    use_tts(app, SarvamTextToSpeech(app.state.settings.model_copy(update={"sarvam_api_key": KEY}),
                                    transport=lambda *_: (403, body)))
    _, reply = sale_preview(client)
    caplog.set_level(logging.DEBUG)
    response = speak(client, {"turn_id": reply["id"]})
    assert response.status_code == 503 and response.json()["error"]["details"]["reason"] == "auth"
    assert KEY not in response.text and KEY not in str(response.headers) and KEY not in caplog.text
    assert "Ramesh" not in caplog.text  # the spoken text is not logged


def test_no_database_lock_is_held_while_sarvam_is_waited_for(client: TestClient, app: FastAPI) -> None:
    _, reply = sale_preview(client)
    release = threading.Event()

    def stuck(*_args: Any) -> tuple[int, bytes]:
        release.wait(5)
        return 200, json.dumps({"audios": [base64.b64encode(MP3).decode()]}).encode()

    use_tts(app, SarvamTextToSpeech(
        app.state.settings.model_copy(update={"sarvam_api_key": KEY, "sarvam_tts_timeout_seconds": 3.0}), transport=stuck))
    result: dict[str, Any] = {}
    worker = threading.Thread(target=lambda: result.update(response=speak(client, {"turn_id": reply["id"]})))
    worker.start()
    time.sleep(0.5)  # the speech request is now waiting on the provider
    started = time.monotonic()
    written = client.post("/api/customers", json={"first_name": "Suresh", "last_name": "Rao"})
    took = time.monotonic() - started
    release.set()
    worker.join(10)
    assert written.status_code == 201 and took < 1.0
    assert result["response"].status_code == 200 and result["response"].content == MP3
    deadline = time.monotonic() + 5
    while TTS_POOL.free_slots != TTS_POOL.max_in_flight and time.monotonic() < deadline:
        time.sleep(0.01)
    assert TTS_POOL.free_slots == TTS_POOL.max_in_flight


# --- Rate limit ----------------------------------------------------------------------------


def test_the_rate_limit_applies(client: TestClient, app: FastAPI, fake: FakeTTS) -> None:
    _, reply = sale_preview(client)
    app.state.tts_limiter = RateLimiter(1)
    assert speak(client, {"turn_id": 987654}).status_code == 404  # refused turns do not count
    assert speak(client, {"turn_id": reply["id"]}).status_code == 200
    response = speak(client, {"turn_id": reply["id"]})
    assert response.status_code == 429 and response.json()["error"]["code"] == "VOICE_RATE_LIMITED"
    assert len(fake.calls) == 1


def test_tts_settings_defaults(app: FastAPI) -> None:
    s = app.state.settings
    assert (s.tts_provider, s.sarvam_tts_model, s.sarvam_tts_timeout_seconds) == ("mock", "bulbul:v4-flash", 10.0)
    assert (s.sarvam_tts_speaker_en, s.sarvam_tts_speaker_hi, s.sarvam_tts_speaker_te) == (
        "aparna_en_companion", "aparna_hi_customer", "kavitha_te_conversation")
    assert app.state.tts_limiter.limit == s.voice_tts_requests_per_minute == 30
    assert TTS_POOL.max_in_flight == 4
