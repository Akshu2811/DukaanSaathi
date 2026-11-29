"""Pending-action confirmation: explicit, atomic, idempotent, concurrency-safe."""

import threading
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import DomainError
from app.modules.assistant import pending, service
from app.modules.ledger import service as ledger
from tests.api import balance, register
from tests.assistant_helpers import Chat, ledger_count
from tests.conftest import FakeClock

TTL = 600


@pytest.fixture
def ramesh(client: TestClient) -> dict:
    return register(client, "Ramesh", "Kumar")


def _status(db: Session, action_id: int) -> tuple[str, int | None, str | None]:
    row = db.execute(
        text("SELECT status, transaction_id, error_code FROM pending_actions WHERE id = :id"),
        {"id": action_id},
    ).one()
    db.rollback()
    return row[0], row[1], row[2]


def test_repeated_confirmation_returns_the_original_transaction(
    client: TestClient, ramesh: dict, db: Session
) -> None:
    chat = Chat(client)
    chat.send("Ramesh took goods worth 500 on credit")
    action = chat.action_id
    first = chat.confirm(action)
    second = chat.confirm(action)
    assert first["transaction"]["id"] == second["transaction"]["id"]
    assert (first["replayed"], second["replayed"]) == (False, True)
    assert ledger_count(client) == 1
    assert balance(client, ramesh["id"]) == 50_000
    assert _status(db, action) == ("confirmed", first["transaction"]["id"], None)


def test_button_then_typed_yes_saves_once(client: TestClient, ramesh: dict) -> None:
    chat = Chat(client)
    chat.send("Ramesh took goods worth 500 on credit")
    chat.confirm()
    chat.send("yes")
    assert ledger_count(client) == 1


def test_cancel_saves_nothing_and_blocks_later_confirmation(
    client: TestClient, ramesh: dict, db: Session
) -> None:
    chat = Chat(client)
    chat.send("Ramesh took goods worth 500 on credit")
    action = chat.action_id
    cancelled = chat.cancel(action)
    assert "Nothing was saved" in cancelled["conversation"]["turns"][-1]["text"]
    error = chat.confirm(action, expect=409)
    assert error["error"]["code"] == "ACTION_CANCELLED"
    assert chat.cancel(action, expect=409)["error"]["code"] == "ACTION_CANCELLED"
    assert ledger_count(client) == 0
    assert _status(db, action) == ("cancelled", None, None)


def test_cannot_cancel_a_saved_sale(client: TestClient, ramesh: dict) -> None:
    chat = Chat(client)
    chat.send("Ramesh took goods worth 500 on credit")
    chat.confirm()
    assert chat.cancel(expect=409)["error"]["code"] == "ACTION_CONFIRMED"
    assert ledger_count(client) == 1


def test_expired_preview_cannot_be_confirmed(
    client: TestClient, ramesh: dict, clock: FakeClock, db: Session
) -> None:
    chat = Chat(client)
    chat.send("Ramesh took goods worth 500 on credit")
    action = chat.action_id
    clock.set("2026-11-28T06:10:01")  # 10 minutes and 1 second later
    error = chat.confirm(action, expect=409)
    assert error["error"]["code"] == "ACTION_EXPIRED"
    assert ledger_count(client) == 0
    assert _status(db, action)[0] == "expired"
    chat.refresh()
    assert chat.step == "idle"
    assert "expired" in chat.reply


def test_typed_yes_after_expiry_explains(client: TestClient, ramesh: dict, clock: FakeClock) -> None:
    chat = Chat(client)
    chat.send("Ramesh took goods worth 500 on credit")
    clock.set("2026-11-28T07:00:00")
    chat.send("yes")
    assert "expired" in chat.reply
    assert ledger_count(client) == 0


def test_ledger_revalidates_at_confirmation(client: TestClient, ramesh: dict, db: Session) -> None:
    chat = Chat(client)
    chat.send("Ramesh took goods worth 500 on credit")
    action = chat.action_id
    # A namesake appears between preview and confirmation: the ledger blocks the save.
    register(client, "Ramesh", "Kumar", "9876543210")
    reply = chat.confirm(action)
    assert reply["transaction"] is None
    assert "verify the customer" in reply["conversation"]["turns"][-1]["text"]
    assert _status(db, action) == ("failed", None, "CUSTOMER_VERIFICATION_REQUIRED")
    assert ledger_count(client) == 0
    assert chat.confirm(action, expect=409)["error"]["code"] == "ACTION_FAILED"


def test_inactive_customer_at_confirmation_fails_cleanly(client: TestClient, ramesh: dict, db: Session) -> None:
    chat = Chat(client)
    chat.send("Ramesh took goods worth 500 on credit")
    db.execute(text("UPDATE customers SET is_active = 0 WHERE id = :id"), {"id": ramesh["id"]})
    db.commit()
    chat.send("yes")
    assert "inactive" in chat.reply
    assert _status(db, _last_action(db)) == ("failed", None, "CUSTOMER_INACTIVE")
    assert ledger_count(client) == 0


def _last_action(db: Session) -> int:
    value = db.execute(text("SELECT max(id) FROM pending_actions")).scalar_one()
    db.rollback()
    return int(value)


def test_lost_race_is_retried_and_saves_once(
    client: TestClient, ramesh: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    chat = Chat(client)
    chat.send("Ramesh took goods worth 500 on credit")
    real = ledger.record_sale
    calls = {"n": 0}

    def flaky(*args: Any, **kwargs: Any) -> Any:
        calls["n"] += 1
        if calls["n"] == 1:
            raise IntegrityError("simulated concurrent insert", None, Exception())
        return real(*args, **kwargs)

    monkeypatch.setattr(pending.ledger, "record_sale", flaky)
    reply = chat.confirm()
    assert calls["n"] == 2
    assert reply["transaction"] is not None
    assert ledger_count(client) == 1


def test_ten_concurrent_confirmations_create_exactly_one_ledger_row(
    client: TestClient, ramesh: dict, app: FastAPI, clock: FakeClock
) -> None:
    chat = Chat(client)
    chat.send("Ramesh took goods worth 500 on credit")
    action = chat.action_id

    barrier = threading.Barrier(10)
    results: list[tuple[int | None, bool]] = []
    errors: list[BaseException] = []
    lock = threading.Lock()

    def confirm() -> None:
        with app.state.session_factory() as db:
            barrier.wait()
            try:
                result = service.handle_confirm(db, 1, action, clock(), TTL)
                with lock:
                    results.append((result.transaction.id if result.transaction else None, result.replayed))
            except BaseException as exc:  # pragma: no cover - reported below
                with lock:
                    errors.append(exc)

    threads = [threading.Thread(target=confirm) for _ in range(10)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)

    assert errors == []
    assert len(results) == 10
    transaction_ids = {tx for tx, _ in results}
    assert len(transaction_ids) == 1 and None not in transaction_ids
    assert sorted(replayed for _, replayed in results) == [False] + [True] * 9
    assert ledger_count(client) == 1
    assert balance(client, ramesh["id"]) == 50_000


def test_concurrent_text_yes_and_button_save_once(
    client: TestClient, ramesh: dict, app: FastAPI, clock: FakeClock
) -> None:
    chat = Chat(client)
    chat.send("Ramesh took goods worth 500 on credit")
    action = chat.action_id
    barrier = threading.Barrier(2)
    failures: list[BaseException] = []

    def by_text() -> None:
        with app.state.session_factory() as db:
            barrier.wait()
            try:
                service.handle_text(db, 1, chat.id, "yes", clock(), TTL)
            except DomainError as exc:  # pragma: no cover
                failures.append(exc)

    def by_button() -> None:
        with app.state.session_factory() as db:
            barrier.wait()
            try:
                service.handle_confirm(db, 1, action, clock(), TTL)
            except DomainError as exc:  # pragma: no cover
                failures.append(exc)

    threads = [threading.Thread(target=by_text), threading.Thread(target=by_button)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)
    assert failures == []
    assert ledger_count(client) == 1
