"""Round 3 Module 3: expenses recorded in the chat.

An expense preview lives in the separate `pending_expenses` table (migration 0010); Round 2's
`pending_actions` table, endpoints and response fields are unchanged. Covered: explicit expense
words only, category / amount / method asked when missing and never guessed, nothing saved before
an explicit yes (typed or button), cancel, expiry, replay, failure at confirmation, concurrent
confirmations, one open preview across all three pending tables (with real threads), database
triggers, separate id spaces, Round 2 response fields, shops and audit."""

import threading
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import DomainError
from app.modules.assistant import service
from app.modules.assistant.replies import rupees
from app.modules.assistant.locales import en, hi, te
from app.modules.expenses import service as expenses_service
from tests.api import sign_in
from tests.api import create_product, opening_stock
from tests.assistant_helpers import Chat, business_snapshot, ledger_count, register_with_aliases
from tests.conftest import FakeClock
from tests.test_chat_purchase_races import run_together
from tests.api import new_shop
from tests.api import headers as api_headers

LOCALE = {"en": en, "hi": hi, "te": te}
TTL = 600




def expense_action(chat: Chat) -> dict | None:
    return chat.last.get("pending_expense")


def button(client: TestClient, action_id: int, what: str, expect: int = 200, shop: int | None = None) -> dict:
    headers = api_headers(shop)
    response = client.post(f"/api/assistant/expense-actions/{action_id}/{what}", headers=headers)
    assert response.status_code == expect, response.text
    return response.json()


def count(db: Session, sql: str) -> int:
    try:
        return int(db.execute(text(sql)).scalar_one())
    finally:
        db.rollback()


def saved(db: Session) -> int:
    return count(db, "SELECT COUNT(*) FROM expenses")


def open_previews(db: Session, conversation_id: int) -> tuple[int, int, int]:
    try:
        return tuple(  # type: ignore[return-value]
            int(db.execute(text(f"SELECT COUNT(*) FROM {t} WHERE conversation_id = :c AND status = 'pending'"),
                           {"c": conversation_id}).scalar_one())
            for t in ("pending_actions", "pending_purchases", "pending_expenses")
        )  # fmt: skip
    finally:
        db.rollback()


def status_of(db: Session, table: str, row_id: int) -> str:
    try:
        return str(db.execute(text(f"SELECT status FROM {table} WHERE id = :i"), {"i": row_id}).scalar_one())
    finally:
        db.rollback()


def held_expense(client: TestClient, message: str = "rent expense 8000 cash") -> Chat:
    chat = Chat(client)
    chat.send(message)
    assert expense_action(chat) is not None, chat.reply
    return chat


# --- the whole flow in three languages ------------------------------------------------------


@pytest.mark.parametrize(
    ("language", "messages", "category", "amount", "method", "yes"),
    [
        ("en", ["Record 500 as electricity expense", "UPI"], "electricity", 50_000, "upi", "yes"),
        ("en", ["paid rent 5000 in cash"], "rent", 500_000, "cash", "yes"),
        ("hi", ["किराया 5000 दिया", "नकद"], "rent", 500_000, "cash", "हाँ"),
        ("hi", ["बिजली का खर्च 800 UPI से"], "electricity", 80_000, "upi", "हाँ"),
        ("te", ["అద్దె 5000 కట్టాను", "నగదు"], "rent", 500_000, "cash", "అవును"),
        ("te", ["జీతం ఖర్చు 3000 నగదు"], "salary", 300_000, "cash", "అవును"),
    ],
)
def test_expense_needs_an_explicit_yes_and_is_saved_once(
    client: TestClient, db: Session, language: str, messages: list[str], category: str, amount: int, method: str, yes: str
) -> None:
    t = LOCALE[language]
    before = business_snapshot(db)
    chat = Chat(client)
    for message in messages:
        body = chat.send(message, language=language)
    preview = expense_action(chat)
    assert preview is not None and chat.step == "awaiting_confirmation", chat.reply
    assert chat.action is None and body["transaction"] is None  # Round 2 fields untouched
    p = preview["preview"]
    assert (p["category"], p["amount_paise"], p["paid_method"], p["spent_on"]) == (category, amount, method, "2026-11-28")
    lines = chat.reply.splitlines()
    assert lines[0] == t.CHECK_EXPENSE and lines[-1] == t.CONFIRM_REASK_EXPENSE
    assert t.EXPENSE_CATEGORIES[category] in chat.reply
    assert (t.UPI_NOTE in chat.reply) == (method == "upi")  # declared, never verified
    after_preview = business_snapshot(db)
    assert {k: v for k, v in after_preview.items() if k != "pending_expenses"} == {
        k: v for k, v in before.items() if k != "pending_expenses"
    }

    body = chat.send(yes, language=language)
    result = body["expense_result"]
    assert result["replayed"] is False
    assert (result["expense"]["category"], result["expense"]["amount_paise"]) == (category, amount)
    assert body["transaction"] is None and ledger_count(client) == 0  # an expense is not a ledger row
    assert saved(db) == 1 and chat.step == "idle" and expense_action(chat) is None
    assert chat.reply == t.expense_saved(rupees, amount, t.EXPENSE_CATEGORIES[category])


def test_missing_details_are_asked_one_at_a_time(client: TestClient, db: Session) -> None:
    chat = Chat(client)
    chat.send("I want to record an expense")
    assert chat.reply == en.EXPENSE_ASK_CATEGORY
    chat.send("transport")
    assert chat.reply == en.EXPENSE_ASK_AMOUNT
    chat.send("250")
    assert chat.reply == en.expense_ask_method(rupees, 25_000)
    chat.send("cash")
    p = expense_action(chat)["preview"]
    assert (p["category"], p["amount_paise"], p["paid_method"]) == ("transport", 25_000, "cash")
    assert saved(db) == 0


def test_two_categories_are_asked_about_never_guessed(client: TestClient) -> None:
    chat = Chat(client)
    chat.send("rent and electricity expense 9000 cash")
    assert chat.reply == en.EXPENSE_ASK_CATEGORY
    chat.send("rent")
    assert expense_action(chat)["preview"]["category"] == "rent"


def test_the_method_is_never_assumed(client: TestClient, db: Session) -> None:
    chat = Chat(client)
    chat.send("salary expense 3000")
    assert chat.reply == en.expense_ask_method(rupees, 300_000)
    chat.send("3500 cash")  # a different amount is not an answer about the 3000
    assert expense_action(chat) is None and en.DIDNT_UNDERSTAND in chat.reply
    chat.send("cash")
    assert expense_action(chat)["preview"]["paid_method"] == "cash"
    assert saved(db) == 0


def test_two_amounts_are_asked_about(client: TestClient) -> None:
    chat = Chat(client)
    chat.send("rent expense 5000 and 3000")
    assert chat.reply == en.EXPENSE_ASK_AMOUNT


def test_too_many_wrong_answers_start_over(client: TestClient, db: Session) -> None:
    chat = Chat(client)
    chat.send("expense")
    for _ in range(3):
        chat.send("blue")
    assert en.START_OVER in chat.reply and chat.step == "idle"
    assert saved(db) == 0


def test_category_words_alone_do_not_start_an_expense(client: TestClient, db: Session) -> None:
    """New category words (transport, repair, ...) only choose a category; they never start an
    expense, so the Round 2 intent of such messages is unchanged."""
    chat = Chat(client)
    chat.send("auto 200")
    assert expense_action(chat) is None and chat.last.get("pending_expense") is None
    assert saved(db) == 0


# --- confirm, cancel, expiry, replay, failure ---------------------------------------------------


def test_button_then_typed_yes_saves_once(client: TestClient, db: Session) -> None:
    chat = held_expense(client)
    action_id = expense_action(chat)["id"]
    body = button(client, action_id, "confirm")
    assert body["expense_result"]["expense"]["amount_paise"] == 800_000
    again = button(client, action_id, "confirm")
    assert again["expense_result"]["replayed"] is True and again["conversation"]["turns"][-1]["text"] == en.ALREADY_SAVED
    chat.send("yes")
    assert saved(db) == 1


def test_typed_no_and_cancel_button_save_nothing(client: TestClient, db: Session) -> None:
    chat = held_expense(client)
    chat.send("no")
    assert chat.reply == en.CANCELLED and expense_action(chat) is None
    chat = held_expense(client)
    action_id = expense_action(chat)["id"]
    body = button(client, action_id, "cancel")
    assert body["conversation"]["turns"][-1]["text"] == en.CANCELLED
    assert status_of(db, "pending_expenses", action_id) == "cancelled"
    assert button(client, action_id, "confirm", expect=409)["error"]["code"] == "ACTION_CANCELLED"
    assert saved(db) == 0


def test_a_saved_expense_cannot_be_cancelled(client: TestClient) -> None:
    chat = held_expense(client)
    action_id = expense_action(chat)["id"]
    button(client, action_id, "confirm")
    assert button(client, action_id, "cancel", expect=409)["error"]["code"] == "ACTION_CONFIRMED"


def test_an_expired_preview_saves_nothing(client: TestClient, db: Session, clock: FakeClock) -> None:
    chat = held_expense(client)
    action_id = expense_action(chat)["id"]
    clock.set("2026-11-28T06:11:00")
    chat.send("yes")
    assert chat.reply == en.EXPIRED and saved(db) == 0
    assert status_of(db, "pending_expenses", action_id) == "expired"
    chat = held_expense(client)
    clock.set("2026-11-28T06:30:00")
    assert button(client, expense_action(chat)["id"], "confirm", expect=409)["error"]["code"] == "ACTION_EXPIRED"
    assert saved(db) == 0


def test_failure_at_confirmation_saves_nothing(client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    chat = held_expense(client)
    action_id = expense_action(chat)["id"]

    def refuse(*args: Any, **kwargs: Any) -> Any:
        raise DomainError("INVALID_AMOUNT", "refused")

    monkeypatch.setattr(expenses_service, "record_expense", refuse)
    chat.send("yes")
    assert saved(db) == 0 and status_of(db, "pending_expenses", action_id) == "failed"
    assert chat.step == "idle"


def test_ten_concurrent_confirmations_save_exactly_one(client: TestClient, db: Session, app: FastAPI) -> None:
    chat = held_expense(client)
    action_id = expense_action(chat)["id"]
    barrier = threading.Barrier(10)
    codes: list[int] = []

    def press() -> None:
        with TestClient(app) as c:
            sign_in(c)
            barrier.wait()
            codes.append(c.post(f"/api/assistant/expense-actions/{action_id}/confirm").status_code)

    threads = [threading.Thread(target=press) for _ in range(10)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)
    assert codes == [200] * 10
    assert saved(db) == 1
    assert count(db, "SELECT COUNT(*) FROM audit_events WHERE action = 'expense.recorded'") == 1


# --- one open preview across all three tables ---------------------------------------------------


@pytest.fixture
def rice(client: TestClient) -> dict:
    product = create_product(client, "Rice", "kg")
    opening_stock(client, product["id"], 10_000)
    return product


def test_an_expense_replaces_an_open_sale_preview(client: TestClient, db: Session) -> None:
    chat = Chat(client)
    chat.send("cash sale of 120")
    sale_id = chat.action_id
    chat.send("rent expense 8000 cash")
    assert en.SUPERSEDED in chat.reply and expense_action(chat) is not None and chat.action is None
    assert status_of(db, "pending_actions", sale_id) == "superseded"
    assert open_previews(db, chat.id) == (0, 0, 1)


def test_a_sale_replaces_an_open_expense_preview(client: TestClient, db: Session) -> None:
    register_with_aliases(client, "Ramesh", "Kumar")
    chat = held_expense(client)
    expense_id = expense_action(chat)["id"]
    chat.send("Ramesh Kumar bought goods for 500 on credit")
    assert chat.action is not None and expense_action(chat) is None
    assert status_of(db, "pending_expenses", expense_id) == "superseded"
    assert open_previews(db, chat.id) == (1, 0, 0)


def test_expense_and_purchase_replace_each_other(client: TestClient, db: Session, rice: dict) -> None:
    chat = held_expense(client)
    expense_id = expense_action(chat)["id"]
    chat.send("I bought 2 kg rice for 100")
    chat.send("nothing")
    assert chat.last.get("pending_purchase") is not None
    assert status_of(db, "pending_expenses", expense_id) == "superseded"
    assert open_previews(db, chat.id) == (0, 1, 0)
    purchase_id = chat.last["pending_purchase"]["id"]
    chat.send("electricity expense 900 UPI")
    assert status_of(db, "pending_purchases", purchase_id) == "superseded"
    assert open_previews(db, chat.id) == (0, 0, 1)


def test_an_expense_message_during_a_sale_question_replaces_the_sale(client: TestClient, db: Session) -> None:
    register_with_aliases(client, "Ravi", "Teja")
    chat = Chat(client)
    chat.send("Ravi Teja bought goods for 500, paid 200")
    chat.send("electricity bill 800 expense")
    assert chat.reply == en.expense_ask_method(rupees, 80_000)
    chat.send("cash")
    assert expense_action(chat) is not None and chat.action is None
    assert business_snapshot(db)["transactions"] == []


def test_questions_keep_the_expense_preview(client: TestClient) -> None:
    chat = held_expense(client)
    action_id = expense_action(chat)["id"]
    chat.send("what are today's sales?")
    assert expense_action(chat)["id"] == action_id
    # Intended change (Day 2, Guided Voice): an expense preview can now be corrected. The old
    # preview is superseded, never saved, and the new one needs its own yes. (Module 3 re-asked.)
    chat.send("UPI was 500")
    corrected = expense_action(chat)
    assert corrected["id"] != action_id
    assert (corrected["preview"]["amount_paise"], corrected["preview"]["paid_method"]) == (50_000, "upi")
    assert chat.reply.splitlines()[0] == en.CORRECTED and chat.reply.splitlines()[-1] == en.CONFIRM_REASK_EXPENSE
    chat.send("hmm")  # a message that changes nothing still re-asks
    assert chat.reply == en.CONFIRM_REASK_EXPENSE and expense_action(chat)["id"] == corrected["id"]


@pytest.mark.parametrize("other", ["cash sale of 120", "I bought 2 kg rice for 100 paid nothing"])
def test_simultaneous_expense_and_other_previews_leave_one(
    client: TestClient, db: Session, app: FastAPI, clock: FakeClock, rice: dict, other: str
) -> None:
    for _ in range(6):
        chat = Chat(client)
        chat.send("hello")
        run_together(app, clock, chat.id, "rent expense 8000 cash", other)
        open_counts = open_previews(db, chat.id)
        assert sum(open_counts) <= 1, open_counts
        try:
            state = service.get_conversation(db, 1, chat.id).state
        finally:
            db.rollback()
        keys = ("pending_action_id", "pending_purchase_id", "pending_expense_id")
        assert [state.get(k) is not None for k in keys] == [n == 1 for n in open_counts]
    assert saved(db) == 0


def test_the_database_refuses_a_second_open_preview(client: TestClient, db: Session, rice: dict) -> None:
    chat = held_expense(client)
    conversation_id = chat.id
    row = ("INSERT INTO {table} (shop_id, conversation_id, status, payload, preview, idempotency_key, expires_at, "
           "created_at) VALUES (1, {c}, 'pending', '{{}}', '{{}}', '{key}', '2026-11-28 07:00:00', '2026-11-28 06:00:00')")  # fmt: skip
    with pytest.raises(IntegrityError, match="open expense preview"):
        db.execute(text(row.format(table="pending_purchases", c=conversation_id, key="p-x")))
    db.rollback()
    with pytest.raises(IntegrityError):  # the partial unique index: one live expense preview
        db.execute(text(row.format(table="pending_expenses", c=conversation_id, key="e-x")))
    db.rollback()
    sale = Chat(client)
    sale.send("cash sale of 120")
    with pytest.raises(IntegrityError, match="already has an open preview"):
        db.execute(text(row.format(table="pending_expenses", c=sale.id, key="e-y")))
    db.rollback()


def test_round_2_and_expense_endpoints_never_share_ids(client: TestClient) -> None:
    chat = held_expense(client)
    action_id = expense_action(chat)["id"]
    r = client.post(f"/api/assistant/actions/{action_id}/confirm")
    assert r.status_code == 404  # not a pending_actions id
    assert button(client, 999, "confirm", expect=404)["error"]["code"] == "ACTION_NOT_FOUND"


def test_round_2_responses_have_no_expense_fields(client: TestClient) -> None:
    chat = Chat(client)
    body = chat.send("cash sale of 120")
    assert "expense_result" not in body and "pending_expense" not in body["conversation"]
    body = chat.send("yes")
    assert "expense_result" not in body


def test_another_shop_cannot_confirm_the_expense(client: TestClient, db: Session) -> None:
    other = new_shop(client, "Second Shop")
    chat = held_expense(client)
    action_id = expense_action(chat)["id"]
    assert button(client, action_id, "confirm", expect=404, shop=other)["error"]["code"] == "ACTION_NOT_FOUND"
    assert saved(db) == 0


def test_the_saved_expense_is_audited_and_keyed_by_the_action(client: TestClient, db: Session) -> None:
    chat = held_expense(client)
    action_id = expense_action(chat)["id"]
    chat.send("yes")
    try:
        key = db.execute(text("SELECT idempotency_key FROM pending_expenses WHERE id = :i"), {"i": action_id}).scalar_one()
        row = db.execute(text("SELECT id, idempotency_key FROM expenses")).one()
        audit = db.execute(text("SELECT action, entity_id FROM audit_events WHERE entity_type = 'expense'")).all()
        linked = db.execute(text("SELECT expense_id FROM pending_expenses WHERE id = :i"), {"i": action_id}).scalar_one()
    finally:
        db.rollback()
    assert key.startswith("asst-e-") and row[1] == key and linked == row[0]
    assert audit == [("expense.recorded", row[0])]
