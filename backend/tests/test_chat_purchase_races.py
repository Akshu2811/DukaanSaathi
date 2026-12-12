"""Cross-table preview races (Round 3 Module 2, approved as "Option C").

A conversation must never end with more than one open preview across `pending_actions` (sales,
repayments) and `pending_purchases`. The database refuses a pending purchase beside a pending
sale or repayment (trigger from 0008). The reverse direction has no database rule, because the
Round 2 `pending_actions` table is not modified; it is kept by the turn design instead:

1. every turn starts with BEGIN IMMEDIATE, so turns on one database are serialized: a second turn
   waits for the first to commit and then reads the committed state and preview rows;
2. each preview creator supersedes every open preview of the conversation in BOTH tables, by
   conversation id (not by the state's stored id), before inserting its own;
3. the conversation state is written with `WHERE state_version = :read_version` in the same
   transaction, so a turn that read a stale version rolls back completely (its preview too).

These tests prove that through the real service with real threads. Ordered scenarios use events,
never fixed sleeps, and check outcomes (which preview survived, what was superseded) instead of
timings, so a slow machine cannot make them fail. The last test documents the known limitation:
a direct database write that bypasses the app can still add a sale preview beside a purchase one.
"""

import threading
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.errors import ConflictError
from app.modules.assistant import pending, pending_purchases, service
from app.modules.assistant.locales import en
from tests.api import create_product, opening_stock
from tests.assistant_helpers import Chat, credit_sale, register_with_aliases
from tests.conftest import FakeClock

TTL = 600
UNFORCED_RUNS = 6
HOLD_SECONDS = 0.3  # how long a held turn waits to see whether the other turn could finish


@pytest.fixture
def shop(client: TestClient) -> Iterator[dict]:
    rice = create_product(client, "Rice", "kg")
    opening_stock(client, rice["id"], 10_000)
    ramesh = register_with_aliases(client, "Ramesh", "Kumar")
    credit_sale(client, ramesh["id"], 50)
    yield {"rice": rice, "ramesh": ramesh}


# --- helpers ---------------------------------------------------------------------------------------


def open_rows(db: Session, conversation_id: int) -> tuple[list[int], list[int]]:
    """Ids of the open (pending) sale/repayment previews and purchase previews."""
    try:
        actions = [r[0] for r in db.execute(
            text("SELECT id FROM pending_actions WHERE conversation_id = :c AND status = 'pending'"), {"c": conversation_id}
        )]  # fmt: skip
        purchases = [r[0] for r in db.execute(
            text("SELECT id FROM pending_purchases WHERE conversation_id = :c AND status = 'pending'"), {"c": conversation_id}
        )]  # fmt: skip
        return actions, purchases
    finally:
        db.rollback()


def assert_consistent(db: Session, conversation_id: int) -> tuple[list[int], list[int]]:
    """At most one open preview across both tables, and the state points at exactly that one."""
    actions, purchases = open_rows(db, conversation_id)
    assert len(actions) + len(purchases) <= 1, (actions, purchases)
    try:
        state = service.get_conversation(db, 1, conversation_id).state
    finally:
        db.rollback()
    assert state.get("pending_action_id") == (actions[0] if actions else None), state
    assert state.get("pending_purchase_id") == (purchases[0] if purchases else None), state
    if actions or purchases:
        assert state["step"] == "awaiting_confirmation"
    return actions, purchases


def status_of(db: Session, table: str, row_id: int) -> str:
    try:
        return str(db.execute(text(f"SELECT status FROM {table} WHERE id = :i"), {"i": row_id}).scalar_one())
    finally:
        db.rollback()


def only_row(db: Session, table: str, conversation_id: int) -> int:
    """The id of the single row the first request created (read from the database, not the state,
    which the second request may already have changed)."""
    try:
        return int(db.execute(text(f"SELECT id FROM {table} WHERE conversation_id = :c"), {"c": conversation_id}).scalar_one())
    finally:
        db.rollback()


def purchase_waiting_for_paid(client: TestClient) -> Chat:
    """A purchase whose next message ("nothing") creates its preview."""
    chat = Chat(client)
    chat.send("I bought 5 kg rice for 250")
    assert chat.reply == en.PURCHASE_ASK_PAID
    return chat


def send(app: FastAPI, clock: FakeClock, conversation_id: int, *messages: str) -> service.TurnResult:
    with app.state.session_factory() as session:
        result = None
        for message in messages:
            result = service.handle_text(session, 1, conversation_id, message, clock(), TTL)
        assert result is not None
        return result


def run_together(app: FastAPI, clock: FakeClock, conversation_id: int, *messages: str) -> None:
    """Send the messages from separate threads, released at the same moment."""
    barrier = threading.Barrier(len(messages))
    errors: list[BaseException] = []

    def one(message: str) -> None:
        barrier.wait()
        try:
            send(app, clock, conversation_id, message)
        except BaseException as exc:  # pragma: no cover - reported below
            errors.append(exc)

    threads = [threading.Thread(target=one, args=(m,)) for m in messages]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)
    assert errors == [], errors


def held(
    monkeypatch: pytest.MonkeyPatch, module: Any, name: str
) -> tuple[threading.Event, threading.Event, dict[str, bool]]:
    """Make `module.name` (a preview creator) pause inside its turn transaction, after inserting its
    preview and before the turn commits, until the other request finishes or HOLD_SECONDS pass.
    Returns (inserted, other_done, seen): seen["other_finished_while_held"] must stay False."""
    real: Callable[..., Any] = getattr(module, name)
    inserted, other_done = threading.Event(), threading.Event()
    seen = {"other_finished_while_held": False}

    def slow(*args: Any, **kwargs: Any) -> Any:
        row = real(*args, **kwargs)
        if not inserted.is_set():
            inserted.set()
            seen["other_finished_while_held"] = other_done.wait(HOLD_SECONDS)
        return row

    monkeypatch.setattr(module, name, slow)
    return inserted, other_done, seen


def first_then_second(
    app: FastAPI, clock: FakeClock, conversation_id: int, first: tuple[str, ...], second: tuple[str, ...],
    inserted: threading.Event, other_done: threading.Event,
) -> dict[str, service.TurnResult]:
    """Run `first` in one thread; send `second` from another thread once `first` has inserted its
    preview (and is still holding the write lock)."""
    results: dict[str, service.TurnResult] = {}
    errors: list[BaseException] = []

    def run_first() -> None:
        try:
            results["first"] = send(app, clock, conversation_id, *first)
        except BaseException as exc:  # pragma: no cover
            errors.append(exc)

    def run_second() -> None:
        try:
            assert inserted.wait(10), "the first request never inserted its preview"
            results["second"] = send(app, clock, conversation_id, *second)
        except BaseException as exc:  # pragma: no cover
            errors.append(exc)
        finally:
            other_done.set()

    threads = [threading.Thread(target=run_first), threading.Thread(target=run_second)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)
    assert errors == [], errors
    return results


# --- simultaneous requests (no forced order) ----------------------------------------------------------


@pytest.mark.parametrize(
    ("other", "kind"),
    [("cash sale of 120", "sale"), ("Ramesh Kumar paid 20 cash", "repayment")],
    ids=["purchase-vs-sale", "purchase-vs-repayment"],
)
def test_simultaneous_purchase_and_sale_or_repayment_leave_one_preview(
    client: TestClient, db: Session, app: FastAPI, clock: FakeClock, shop: dict, other: str, kind: str
) -> None:
    for _ in range(UNFORCED_RUNS):
        chat = purchase_waiting_for_paid(client)
        run_together(app, clock, chat.id, "nothing", other)
        actions, purchases = assert_consistent(db, chat.id)
        # Whichever ran first, the sale/repayment preview is the one left open: if it ran second it
        # replaced the purchase preview; if it ran first it replaced the purchase in progress, and
        # "nothing" was then only an answer to its confirmation question.
        assert len(actions) == 1 and purchases == []


def test_simultaneous_new_sale_and_new_purchase_beside_an_open_purchase(
    client: TestClient, db: Session, app: FastAPI, clock: FakeClock, shop: dict
) -> None:
    for _ in range(UNFORCED_RUNS):
        chat = purchase_waiting_for_paid(client)
        chat.send("nothing")
        old = chat.last["pending_purchase"]["id"]
        run_together(app, clock, chat.id, "cash sale of 120", "I bought 2 kg rice for 100")
        assert_consistent(db, chat.id)
        assert status_of(db, "pending_purchases", old) == "superseded"


# --- forced order: the first request holds the write lock with its preview inserted ------------------


@pytest.mark.parametrize(
    ("other", "kind"),
    [("cash sale of 120", "sale"), ("Ramesh Kumar paid 20 cash", "repayment")],
    ids=["then-sale", "then-repayment"],
)
def test_purchase_first_then_sale_or_repayment_waits_and_replaces_it(
    client: TestClient, db: Session, app: FastAPI, clock: FakeClock, shop: dict,
    monkeypatch: pytest.MonkeyPatch, other: str, kind: str,
) -> None:
    chat = purchase_waiting_for_paid(client)
    inserted, other_done, seen = held(monkeypatch, pending_purchases, "create")
    results = first_then_second(app, clock, chat.id, ("nothing",), (other,), inserted, other_done)

    # The second request could not finish while the purchase turn held the lock with its preview.
    assert seen["other_finished_while_held"] is False
    # It then saw the committed purchase preview and replaced it (outcome, not timing).
    assert set(results) == {"first", "second"}
    purchase_id = only_row(db, "pending_purchases", chat.id)
    assert status_of(db, "pending_purchases", purchase_id) == "superseded"
    actions, purchases = assert_consistent(db, chat.id)
    assert len(actions) == 1 and purchases == []
    chat.refresh()
    assert en.SUPERSEDED in chat.reply and chat.action["kind"] == kind


@pytest.mark.parametrize(
    ("first", "kind"),
    [("cash sale of 120", "sale"), ("Ramesh Kumar paid 20 cash", "repayment")],
    ids=["sale-first", "repayment-first"],
)
def test_sale_or_repayment_first_then_purchase_waits_and_replaces_it(
    client: TestClient, db: Session, app: FastAPI, clock: FakeClock, shop: dict,
    monkeypatch: pytest.MonkeyPatch, first: str, kind: str,
) -> None:
    chat = Chat(client)
    inserted, other_done, seen = held(monkeypatch, pending, "create")
    results = first_then_second(
        app, clock, chat.id, (first,), ("I bought 2 kg rice for 100", "nothing"), inserted, other_done
    )

    assert seen["other_finished_while_held"] is False
    assert set(results) == {"first", "second"}
    action_id = only_row(db, "pending_actions", chat.id)
    assert status_of(db, "pending_actions", action_id) == "superseded"
    actions, purchases = assert_consistent(db, chat.id)
    assert actions == [] and len(purchases) == 1


# --- rollback and retry ------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("setup", "message", "table"),
    [(("I bought 5 kg rice for 250",), "nothing", "pending_purchases"), ((), "cash sale of 120", "pending_actions")],
    ids=["purchase-preview", "sale-preview"],
)
def test_a_stale_state_write_rolls_back_the_new_preview_and_a_retry_succeeds(
    client: TestClient, db: Session, app: FastAPI, clock: FakeClock, shop: dict,
    monkeypatch: pytest.MonkeyPatch, setup: tuple[str, ...], message: str, table: str,
) -> None:
    """If another writer changed the conversation after the turn read it, the conditional state
    write fails and the WHOLE turn rolls back, including the preview it inserted."""
    chat = Chat(client)
    for m in setup:
        chat.send(m)
    before_version = chat.refresh()["state_version"]
    real = service.write_state
    calls = {"n": 0}

    def stale_once(*args: Any, expected_version: int, **kwargs: Any) -> None:
        calls["n"] += 1
        if calls["n"] == 1:  # behave as if the version had moved on since the read
            return real(*args, expected_version=expected_version - 1, **kwargs)
        return real(*args, expected_version=expected_version, **kwargs)

    monkeypatch.setattr(service, "write_state", stale_once)
    with app.state.session_factory() as session, pytest.raises(ConflictError) as error:
        service.handle_text(session, 1, chat.id, message, clock(), TTL)
    assert error.value.code == "CONVERSATION_CHANGED"
    try:
        rows = db.execute(text(f"SELECT COUNT(*) FROM {table} WHERE conversation_id = :c"), {"c": chat.id}).scalar_one()
    finally:
        db.rollback()
    assert rows == 0  # the inserted preview was rolled back with the turn
    assert chat.refresh()["state_version"] == before_version
    assert_consistent(db, chat.id)

    send(app, clock, chat.id, message)  # the shopkeeper sends it again
    actions, purchases = assert_consistent(db, chat.id)
    assert len(actions) + len(purchases) == 1


# --- the documented limitation ---------------------------------------------------------------------------------


def test_direct_database_writes_are_guarded_in_one_direction_only(
    client: TestClient, db: Session, shop: dict
) -> None:
    """Known limitation (no trigger on the Round 2 `pending_actions` table, by decision): a write
    that bypasses the app can add a sale preview beside an open purchase preview. The reverse is
    refused by 0008's trigger. All app paths go through a turn, so the app never does this."""
    chat = purchase_waiting_for_paid(client)
    chat.send("nothing")
    db.execute(
        text("INSERT INTO pending_actions (shop_id, conversation_id, kind, status, payload, preview, evidence, "
             "idempotency_key, expires_at, created_at) VALUES (1, :c, 'sale', 'pending', '{}', '{}', '{}', 'raw-1', "
             "'2030-01-01', '2026-01-01')"),
        {"c": chat.id},
    )  # fmt: skip
    both = db.execute(
        text("SELECT (SELECT COUNT(*) FROM pending_actions WHERE conversation_id = :c AND status = 'pending'), "
             "(SELECT COUNT(*) FROM pending_purchases WHERE conversation_id = :c AND status = 'pending')"),
        {"c": chat.id},
    ).one()  # fmt: skip
    db.rollback()  # the raw row is never kept
    assert tuple(both) == (1, 1)  # accepted by the database: the guard for this direction is the turn design
    sale = Chat(client)
    sale.send("cash sale of 120")
    with pytest.raises(Exception, match="open sale or repayment preview"):
        db.execute(
            text("INSERT INTO pending_purchases (shop_id, conversation_id, status, payload, preview, idempotency_key, "
                 "expires_at, created_at) VALUES (1, :c, 'pending', '{}', '{}', 'raw-2', '2030-01-01', '2026-01-01')"),
            {"c": sale.id},
        )  # fmt: skip
    db.rollback()
