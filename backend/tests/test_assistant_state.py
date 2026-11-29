"""Conversation state concurrency and the selection-only API contract."""

import threading
import time
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.errors import ConflictError
from app.modules.assistant import service
from app.modules.assistant.dialogue import initial_state
from tests.api import register
from tests.assistant_helpers import Chat, ledger_count
from tests.conftest import FakeClock

TTL = 600


def test_concurrent_messages_are_all_applied_in_order(
    client: TestClient, app: FastAPI, clock: FakeClock
) -> None:
    chat = Chat(client)
    barrier = threading.Barrier(10)
    errors: list[BaseException] = []

    def send(i: int) -> None:
        with app.state.session_factory() as db:
            barrier.wait()
            try:
                service.handle_text(db, 1, chat.id, f"hello {i}", clock(), TTL)
            except BaseException as exc:  # pragma: no cover
                errors.append(exc)

    threads = [threading.Thread(target=send, args=(i,)) for i in range(10)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)

    assert errors == []
    convo = chat.refresh()
    assert convo["state_version"] == 10  # every turn was written exactly once
    users = [t["text"] for t in convo["turns"] if t["role"] == "user"]
    assert sorted(users) == sorted(f"hello {i}" for i in range(10))


def test_stale_conditional_write_is_rejected(client: TestClient, app: FastAPI, clock: FakeClock) -> None:
    chat = Chat(client)
    with app.state.session_factory() as reader:
        version = service.get_conversation(reader, 1, chat.id).state_version
        reader.rollback()

        chat.send("hello")  # another writer moves the conversation forward

        with pytest.raises(ConflictError) as error:
            service.write_state(
                reader, chat.id, expected_version=version, state=initial_state(), now=clock()
            )
        assert error.value.code == "CONVERSATION_CHANGED"
        reader.rollback()
    assert chat.refresh()["state_version"] == version + 1


def test_no_database_lock_is_held_during_extraction(
    client: TestClient, app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    chat = Chat(client)
    real = service.extract
    seen: dict[str, Any] = {}

    def extract_while_writing(message: str, *args: Any) -> Any:  # args: the LLM provider (2D)
        started = time.monotonic()
        with app.state.session_factory() as other:  # another writer during extraction
            other.execute(
                text("INSERT INTO shops (name, created_at) VALUES ('Writer', :now)"),
                {"now": "2026-11-28 06:00:00"},
            )
            other.commit()
        seen["seconds"] = time.monotonic() - started
        return real(message, *args)

    monkeypatch.setattr(service, "extract", extract_while_writing)
    chat.send("hello")
    assert seen["seconds"] < 2  # would wait 5 s and fail with "database is locked" otherwise


# --- Selection contract --------------------------------------------------------------------


@pytest.fixture
def two_rameshes(client: TestClient) -> tuple[dict, dict]:
    return register(client, "Ramesh", "Kumar"), register(client, "Ramesh", "Reddy")


def test_selection_must_be_offered(client: TestClient, two_rameshes: tuple[dict, dict]) -> None:
    other = register(client, "Suresh", "Rao")
    chat = Chat(client)
    chat.send("Ramesh bought goods for 500 fully paid")
    error = chat.select("candidate", other["id"], expect=422)
    assert error["error"]["code"] == "SELECTION_NOT_OFFERED"
    assert chat.refresh()["offer"] is not None  # a rejected selection changes nothing


def test_selection_of_wrong_card_type_is_rejected(client: TestClient, two_rameshes: tuple[dict, dict]) -> None:
    chat = Chat(client)
    chat.send("Ramesh bought goods for 500 fully paid")
    error = chat.select("verify_namesake", two_rameshes[0]["id"], expect=422)
    assert error["error"]["code"] == "SELECTION_NOT_OFFERED"


def test_stale_offer_is_rejected(client: TestClient, two_rameshes: tuple[dict, dict]) -> None:
    chat = Chat(client)
    chat.send("Ramesh bought goods for 500 fully paid")
    old_offer = chat.last["offer"]["offer_id"]
    chat.send("hmm")  # a later turn invalidates the cards
    error = chat.select("candidate", two_rameshes[0]["id"], offer_id=old_offer, expect=409)
    assert error["error"]["code"] == "SELECTION_STALE"


def test_offer_cannot_be_reused(client: TestClient, two_rameshes: tuple[dict, dict]) -> None:
    chat = Chat(client)
    chat.send("Ramesh bought goods for 500 fully paid")
    offer = chat.last["offer"]["offer_id"]
    chat.select("candidate", two_rameshes[0]["id"])
    error = chat.select("candidate", two_rameshes[1]["id"], offer_id=offer, expect=409)
    assert error["error"]["code"] == "SELECTION_STALE"
    assert ledger_count(client) == 0


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"text": "   "},
        {"text": "hi", "selection": {"offer_id": "1-1", "type": "candidate", "customer_id": 1}},
        {"selection": {"offer_id": "1-1", "type": "alias", "customer_id": 1}},
        {"selection": {"offer_id": "1-1", "type": "candidate", "customer_id": "1"}},
    ],
)
def test_message_body_needs_exactly_one_of_text_or_selection(client: TestClient, body: dict) -> None:
    chat = Chat(client)
    response = client.post(f"/api/assistant/conversations/{chat.id}/messages", json=body)
    assert response.status_code == 422


def test_unknown_action_and_conversation(client: TestClient) -> None:
    assert client.post("/api/assistant/actions/999/confirm").status_code == 404
    assert client.get("/api/assistant/conversations/999").status_code == 404
