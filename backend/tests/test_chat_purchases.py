"""Round 3 Module 2: purchases recorded in the chat (approved "Option B").

A purchase preview lives in the separate `pending_purchases` table; Round 2's `pending_actions`
table, endpoints and response fields are unchanged. These tests cover: explicit purchase language
only, questions for anything missing (never guessed), nothing saved before an explicit yes,
confirmation by typed yes or the button, cancellation, expiry, replay, concurrent confirmation,
a failure at confirmation, one open preview across both tables, separate id spaces and shops."""

import threading
from datetime import timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.assistant import pending_purchases, service
from app.modules.assistant.locales import en, hi, te
from tests.api import create_product, opening_stock, stock
from tests.assistant_helpers import Chat, business_snapshot, ledger_count, register_with_aliases
from tests.conftest import FakeClock
from tests.api import new_shop
from tests.api import headers as api_headers

LOCALE = {"en": en, "hi": hi, "te": te}
TTL = 600


@pytest.fixture
def rice(client: TestClient) -> dict:
    product = create_product(client, "Rice", "kg")
    opening_stock(client, product["id"], 10_000)
    for alias in ("चावल", "బియ్యం"):
        response = client.post(f"/api/products/{product['id']}/aliases", json={"alias": alias, "confirmed": True})
        assert response.status_code == 201, response.text
    return product


def purchase_action(chat: Chat) -> dict | None:
    return chat.last.get("pending_purchase")


def confirm_purchase(client: TestClient, action_id: int, expect: int = 200, shop: int | None = None) -> dict:
    headers = api_headers(shop)
    response = client.post(f"/api/assistant/purchase-actions/{action_id}/confirm", headers=headers)
    assert response.status_code == expect, response.text
    return response.json()


def cancel_purchase(client: TestClient, action_id: int, expect: int = 200) -> dict:
    response = client.post(f"/api/assistant/purchase-actions/{action_id}/cancel")
    assert response.status_code == expect, response.text
    return response.json()


def count(db: Session, sql: str) -> int:
    try:
        return int(db.execute(text(sql)).scalar_one())
    finally:
        db.rollback()


def purchases_saved(db: Session) -> int:
    return count(db, "SELECT COUNT(*) FROM purchases")


def open_previews(db: Session, conversation_id: int) -> int:
    return count(
        db,
        f"SELECT (SELECT COUNT(*) FROM pending_actions WHERE conversation_id = {conversation_id} AND status = 'pending')"
        f" + (SELECT COUNT(*) FROM pending_purchases WHERE conversation_id = {conversation_id} AND status = 'pending')",
    )


def status_of(db: Session, table: str, action_id: int) -> str:
    try:
        return str(db.execute(text(f"SELECT status FROM {table} WHERE id = :i"), {"i": action_id}).scalar_one())
    finally:
        db.rollback()


def held_purchase(client: TestClient, message: str = "I bought 10 kg rice from Sharma Traders for 400") -> Chat:
    """A purchase preview waiting for yes: ₹400, ₹200 paid in cash."""
    chat = Chat(client)
    chat.send(message)
    chat.send("200")
    chat.send("cash")
    assert purchase_action(chat) is not None, chat.reply
    return chat


# --- the whole flow in three languages ------------------------------------------------------


@pytest.mark.parametrize(
    ("language", "messages", "paid", "method"),
    [
        ("en", ["I bought 10 kg rice from Sharma Traders for 400", "200", "cash"], 20_000, "cash"),
        ("hi", ["मैंने शर्मा जी से 10 किलो चावल 400 रुपये में खरीदा", "200 रुपये नकद"], 20_000, "cash"),
        ("te", ["నేను శర్మ నుండి 10 కిలోలు బియ్యం 400 రూపాయలకు కొన్నాను", "400 UPI"], 40_000, "upi"),
    ],
)
def test_purchase_needs_an_explicit_yes_and_is_saved_once(
    client: TestClient, db: Session, rice: dict, language: str, messages: list[str], paid: int, method: str
) -> None:
    t = LOCALE[language]
    before = business_snapshot(db)
    chat = Chat(client)
    for message in messages:
        body = chat.send(message, language=language)
    preview = purchase_action(chat)
    assert preview is not None and chat.step == "awaiting_confirmation"
    assert chat.action is None and body["transaction"] is None  # Round 2 fields untouched
    p = preview["preview"]
    assert (p["total_paise"], p["paid_paise"], p["paid_method"]) == (40_000, paid, method)
    assert p["lines"][0]["quantity_milli"] == 10_000 and p["lines"][0]["stock_after_milli"] == 20_000
    assert chat.reply.splitlines()[0] == t.CHECK_PURCHASE
    assert chat.reply.splitlines()[-1] == t.CONFIRM_REASK_PURCHASE
    if method == "upi":
        assert t.UPI_NOTE in chat.reply  # declared, never verified
    # Nothing is saved before the yes (the preview row is the only change).
    after_preview = business_snapshot(db)
    assert {k: v for k, v in after_preview.items() if k != "pending_purchases"} == {
        k: v for k, v in before.items() if k != "pending_purchases"
    }
    assert stock(client, rice["id"]) == 10_000

    body = chat.send({"en": "yes", "hi": "हाँ", "te": "అవును"}[language], language=language)
    result = body["purchase_result"]
    assert result["replayed"] is False and result["purchase"]["total_paise"] == 40_000
    assert result["purchase"]["outstanding_paise"] == 40_000 - paid
    assert body["transaction"] is None and ledger_count(client) == 0  # a purchase is not a ledger row
    assert purchases_saved(db) == 1 and stock(client, rice["id"]) == 20_000
    assert chat.step == "idle" and purchase_action(chat) is None
    assert chat.reply == t.purchase_saved(lambda x: f"₹{x // 100}", 40_000, 40_000 - paid)


def test_missing_details_are_asked_one_at_a_time(client: TestClient, db: Session, rice: dict) -> None:
    chat = Chat(client)
    chat.send("I bought stock from the wholesaler")
    assert chat.reply == en.PURCHASE_ASK_PRODUCT
    chat.send("sugar")  # not in the product list: never guessed
    assert chat.reply.splitlines() == [en.purchase_product_not_found("sugar"), en.PURCHASE_ASK_PRODUCT]
    chat.send("rice")
    assert chat.reply == en.PURCHASE_ASK_QUANTITY
    chat.send("5 kg")
    assert chat.reply == en.PURCHASE_ASK_TOTAL
    chat.send("250")
    assert chat.reply == en.PURCHASE_ASK_PAID
    chat.send("nothing")
    p = purchase_action(chat)["preview"]
    assert (p["paid_paise"], p["paid_method"], p["payment_status"], p["outstanding_paise"]) == (0, None, "unpaid", 25_000)
    assert purchases_saved(db) == 0


def test_payment_method_is_never_assumed(client: TestClient, rice: dict) -> None:
    chat = Chat(client)
    chat.send("I bought 5 kg rice for 250")
    chat.send("100")
    assert chat.reply == en.purchase_ask_method(lambda x: f"₹{x // 100}", 10_000)
    assert purchase_action(chat) is None
    chat.send("200 upi")  # a different amount than the one asked about (as Bug 13): asked again
    assert purchase_action(chat) is None and en.DIDNT_UNDERSTAND in chat.reply
    chat.send("100 upi")
    assert purchase_action(chat)["preview"]["paid_method"] == "upi"


def test_paid_more_than_the_total_is_asked_again(client: TestClient, rice: dict) -> None:
    chat = Chat(client)
    chat.send("I bought 5 kg rice for 250")
    chat.send("300")
    assert chat.reply.splitlines()[-1] == en.PURCHASE_ASK_PAID
    assert "can't be more than the purchase total" in chat.reply
    assert purchase_action(chat) is None


def test_a_unit_price_is_never_taken_as_the_total(client: TestClient, rice: dict) -> None:
    chat = Chat(client)
    chat.send("I bought 3 kg rice at 60 per kg")
    assert chat.reply == en.PURCHASE_ASK_TOTAL  # never multiplied for the shopkeeper
    chat.send("180")
    chat.send("all")
    chat.send("cash")
    p = purchase_action(chat)["preview"]
    assert (p["total_paise"], p["paid_paise"], p["payment_status"]) == (18_000, 18_000, "paid")


def test_product_and_amount_alone_are_not_a_purchase(client: TestClient, db: Session, rice: dict) -> None:
    """Approved safeguard: purchase intent needs explicit purchase language."""
    chat = Chat(client)
    chat.send("10 kg rice 400")
    assert purchase_action(chat) is None
    assert count(db, "SELECT COUNT(*) FROM pending_purchases") == 0


def test_too_many_wrong_answers_start_over(client: TestClient, db: Session, rice: dict) -> None:
    chat = Chat(client)
    chat.send("I bought stock from the wholesaler")
    for _ in range(3):
        chat.send("sugar")
    assert chat.reply == en.START_OVER and chat.step == "idle"
    assert count(db, "SELECT COUNT(*) FROM pending_purchases") == 0


# --- confirmation, replay, cancellation, expiry ------------------------------------------------


def test_button_then_typed_yes_saves_once(client: TestClient, db: Session, rice: dict) -> None:
    chat = held_purchase(client)
    action_id = purchase_action(chat)["id"]
    first = confirm_purchase(client, action_id)
    assert first["purchase_result"]["replayed"] is False
    chat.refresh()
    body = chat.send("yes")  # the conversation is idle again (as in Round 2): nothing more is saved
    assert "purchase_result" not in body and purchases_saved(db) == 1
    again = confirm_purchase(client, action_id)
    assert again["purchase_result"]["replayed"] is True
    assert again["purchase_result"]["purchase"]["id"] == first["purchase_result"]["purchase"]["id"]
    assert purchases_saved(db) == 1 and stock(client, rice["id"]) == 20_000


def test_typed_no_and_cancel_button_save_nothing(client: TestClient, db: Session, rice: dict) -> None:
    chat = held_purchase(client)
    chat.send("no")
    assert chat.reply == en.CANCELLED and purchase_action(chat) is None
    chat = held_purchase(client)
    action_id = purchase_action(chat)["id"]
    body = cancel_purchase(client, action_id)
    assert body["conversation"].get("pending_purchase") is None
    error = confirm_purchase(client, action_id, expect=409)
    assert error["error"]["code"] == "ACTION_CANCELLED"
    assert purchases_saved(db) == 0 and stock(client, rice["id"]) == 10_000


def test_a_saved_purchase_cannot_be_cancelled(client: TestClient, rice: dict) -> None:
    chat = held_purchase(client)
    action_id = purchase_action(chat)["id"]
    confirm_purchase(client, action_id)
    assert cancel_purchase(client, action_id, expect=409)["error"]["code"] == "ACTION_CONFIRMED"


def test_an_expired_preview_saves_nothing(client: TestClient, db: Session, rice: dict, clock: FakeClock) -> None:
    chat = held_purchase(client)
    action_id = purchase_action(chat)["id"]
    clock.now = clock.now + timedelta(seconds=TTL + 1)
    chat.send("yes")
    assert chat.reply == en.EXPIRED and chat.step == "idle"
    assert status_of(db, "pending_purchases", action_id) == "expired"
    assert confirm_purchase(client, action_id, expect=409)["error"]["code"] == "ACTION_EXPIRED"
    assert purchases_saved(db) == 0


def test_expired_button_press_reports_expiry(client: TestClient, db: Session, rice: dict, clock: FakeClock) -> None:
    chat = held_purchase(client)
    action_id = purchase_action(chat)["id"]
    clock.now = clock.now + timedelta(seconds=TTL + 1)
    assert confirm_purchase(client, action_id, expect=409)["error"]["code"] == "ACTION_EXPIRED"
    assert status_of(db, "pending_purchases", action_id) == "expired" and purchases_saved(db) == 0


def test_failure_at_confirmation_saves_nothing(client: TestClient, db: Session, rice: dict) -> None:
    chat = held_purchase(client)
    action_id = purchase_action(chat)["id"]
    assert client.patch(f"/api/products/{rice['id']}", json={"is_active": False}).status_code == 200
    chat.send("yes")
    assert chat.reply == en.error(lambda x: f"₹{x // 100}", "PRODUCT_INACTIVE", {})
    assert status_of(db, "pending_purchases", action_id) == "failed"
    assert purchases_saved(db) == 0 and chat.step == "idle"


def test_lost_race_is_retried_and_saves_once(
    client: TestClient, db: Session, rice: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    chat = held_purchase(client)
    real = pending_purchases.purchases.record_purchase
    calls = {"n": 0}

    def flaky(*args: Any, **kwargs: Any) -> Any:
        calls["n"] += 1
        if calls["n"] == 1:
            raise IntegrityError("simulated concurrent insert", None, Exception())
        return real(*args, **kwargs)

    monkeypatch.setattr(pending_purchases.purchases, "record_purchase", flaky)
    body = confirm_purchase(client, purchase_action(chat)["id"])
    assert calls["n"] == 2 and body["purchase_result"]["replayed"] is False
    assert purchases_saved(db) == 1


def test_ten_concurrent_confirmations_save_exactly_one_purchase(
    client: TestClient, db: Session, rice: dict, app: FastAPI, clock: FakeClock
) -> None:
    chat = held_purchase(client)
    action_id = purchase_action(chat)["id"]
    barrier = threading.Barrier(10)
    results: list[tuple[int | None, bool]] = []
    errors: list[BaseException] = []
    lock = threading.Lock()

    def confirm() -> None:
        with app.state.session_factory() as session:
            barrier.wait()
            try:
                result = service.handle_purchase_confirm(session, 1, action_id, clock(), TTL)
                with lock:
                    results.append((result.purchase.id if result.purchase else None, result.purchase_replayed))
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
    assert len({pid for pid, _ in results}) == 1 and None not in {pid for pid, _ in results}
    assert sorted(replayed for _, replayed in results) == [False] + [True] * 9
    assert purchases_saved(db) == 1 and stock(client, rice["id"]) == 20_000


def test_concurrent_typed_yes_and_button_save_once(
    client: TestClient, db: Session, rice: dict, app: FastAPI, clock: FakeClock
) -> None:
    chat = held_purchase(client)
    action_id = purchase_action(chat)["id"]
    barrier = threading.Barrier(2)
    errors: list[BaseException] = []

    def by_text() -> None:
        with app.state.session_factory() as session:
            barrier.wait()
            try:
                service.handle_text(session, 1, chat.id, "yes", clock(), TTL)
            except BaseException as exc:  # pragma: no cover
                errors.append(exc)

    def by_button() -> None:
        with app.state.session_factory() as session:
            barrier.wait()
            try:
                service.handle_purchase_confirm(session, 1, action_id, clock(), TTL)
            except BaseException as exc:  # pragma: no cover
                errors.append(exc)

    threads = [threading.Thread(target=by_text), threading.Thread(target=by_button)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)
    assert errors == []
    assert purchases_saved(db) == 1 and stock(client, rice["id"]) == 20_000


# --- one open preview across both tables ---------------------------------------------------------


def test_a_purchase_replaces_an_open_sale_preview(client: TestClient, db: Session, rice: dict) -> None:
    chat = Chat(client)
    chat.send("cash sale of 120")
    sale_id = chat.action_id
    chat.send("I bought 5 kg rice for 250")
    assert chat.reply.splitlines()[0] == en.SUPERSEDED
    assert chat.action is None and status_of(db, "pending_actions", sale_id) == "superseded"
    chat.send("nothing")
    assert open_previews(db, chat.id) == 1
    # The replaced sale can no longer be confirmed through the Round 2 endpoint.
    assert chat.confirm(sale_id, expect=409)["error"]["code"] == "ACTION_SUPERSEDED"
    chat.send("yes")
    assert ledger_count(client) == 0 and purchases_saved(db) == 1


def test_a_sale_replaces_an_open_purchase_preview(client: TestClient, db: Session, rice: dict) -> None:
    chat = held_purchase(client)
    purchase_id = purchase_action(chat)["id"]
    chat.send("cash sale of 50")
    assert chat.reply.splitlines()[0] == en.SUPERSEDED
    assert purchase_action(chat) is None and chat.action is not None
    assert status_of(db, "pending_purchases", purchase_id) == "superseded"
    assert open_previews(db, chat.id) == 1
    assert confirm_purchase(client, purchase_id, expect=409)["error"]["code"] == "ACTION_SUPERSEDED"
    body = chat.send("yes")
    assert body["transaction"]["total_paise"] == 5_000 and "purchase_result" not in body
    assert purchases_saved(db) == 0 and ledger_count(client) == 1


def test_a_purchase_replaces_an_open_repayment_preview(client: TestClient, db: Session, rice: dict) -> None:
    from tests.assistant_helpers import credit_sale

    ramesh = register_with_aliases(client, "Ramesh", "Kumar")
    credit_sale(client, ramesh["id"], 500)
    chat = Chat(client)
    chat.send("Ramesh Kumar paid 200 cash")
    payment_id = chat.action_id
    chat.send("I bought 5 kg rice for 250")
    assert status_of(db, "pending_actions", payment_id) == "superseded"
    chat.send("nothing")
    assert open_previews(db, chat.id) == 1 and purchase_action(chat) is not None


def test_a_purchase_message_during_a_sale_question_replaces_the_sale(client: TestClient, rice: dict) -> None:
    register_with_aliases(client, "Ravi", "Teja")
    chat = Chat(client)
    chat.send("Ravi Teja bought goods for 500, paid 200")  # asks cash or UPI
    chat.send("I bought 10 kg rice from the wholesaler for 400")
    assert chat.reply == en.PURCHASE_ASK_PAID
    chat.send("nothing")
    assert purchase_action(chat) is not None and chat.action is None


def test_a_new_purchase_replaces_the_previous_purchase_preview(client: TestClient, db: Session, rice: dict) -> None:
    chat = held_purchase(client)
    first = purchase_action(chat)["id"]
    chat.send("I bought 2 kg rice for 100")
    assert status_of(db, "pending_purchases", first) == "superseded"
    chat.send("nothing")
    assert purchase_action(chat)["preview"]["total_paise"] == 10_000
    assert open_previews(db, chat.id) == 1


def test_questions_and_cancel_keep_the_purchase_preview(client: TestClient, db: Session, rice: dict) -> None:
    chat = held_purchase(client)
    action_id = purchase_action(chat)["id"]
    chat.send("how much rice do I have")
    assert purchase_action(chat)["id"] == action_id
    assert chat.reply.splitlines()[-1] == en.CONFIRM_REASK_PURCHASE
    chat.send("cancel")
    assert status_of(db, "pending_purchases", action_id) == "cancelled" and purchases_saved(db) == 0


def test_the_database_refuses_a_second_open_preview(client: TestClient, db: Session) -> None:
    """Migration 0008's trigger: no pending purchase while the conversation has a pending sale."""
    chat = Chat(client)
    chat.send("cash sale of 120")
    with pytest.raises(IntegrityError, match="open sale or repayment preview"):
        db.execute(
            text(
                "INSERT INTO pending_purchases (shop_id, conversation_id, status, payload, preview, idempotency_key, "
                "expires_at, created_at) VALUES (1, :c, 'pending', '{}', '{}', 'k-x', '2030-01-01', '2026-01-01')"
            ),
            {"c": chat.id},
        )
    db.rollback()


# --- separate ids, separate fields, shops -----------------------------------------------------------


def test_round_2_and_purchase_endpoints_never_share_ids(client: TestClient, db: Session, rice: dict) -> None:
    chat = held_purchase(client)
    purchase_id = purchase_action(chat)["id"]
    assert count(db, "SELECT COUNT(*) FROM pending_actions") == 0
    # The Round 2 endpoint only knows pending_actions ids.
    assert chat.confirm(purchase_id, expect=404)["error"]["code"] == "ACTION_NOT_FOUND"
    assert chat.cancel(purchase_id, expect=404)["error"]["code"] == "ACTION_NOT_FOUND"
    sale = Chat(client)
    sale.send("cash sale of 120")
    sale_id = sale.action_id
    assert confirm_purchase(client, sale_id + 100, expect=404)["error"]["code"] == "ACTION_NOT_FOUND"
    assert purchases_saved(db) == 0 and ledger_count(client) == 0


def test_round_2_responses_have_no_purchase_fields(client: TestClient) -> None:
    chat = Chat(client)
    assert "pending_purchase" not in chat.last
    body = chat.send("cash sale of 120")
    assert "pending_purchase" not in body["conversation"] and "purchase_result" not in body
    body = chat.confirm()
    assert "purchase_result" not in body and body["transaction"]["total_paise"] == 12_000


def test_another_shop_cannot_confirm_the_purchase(client: TestClient, db: Session, rice: dict) -> None:
    chat = held_purchase(client)
    action_id = purchase_action(chat)["id"]
    other = new_shop(client, "Second Shop")
    assert confirm_purchase(client, action_id, expect=404, shop=other)["error"]["code"] == "ACTION_NOT_FOUND"
    assert purchases_saved(db) == 0


def test_the_saved_purchase_is_audited_and_keyed_by_the_action(client: TestClient, db: Session, rice: dict) -> None:
    chat = held_purchase(client)
    chat.send("yes")
    key = db.execute(text("SELECT idempotency_key FROM purchases")).scalar_one()
    action_key = db.execute(text("SELECT idempotency_key FROM pending_purchases")).scalar_one()
    actions = [r[0] for r in db.execute(text("SELECT action FROM audit_events WHERE action LIKE 'purchase.%'"))]
    db.rollback()
    assert key == action_key and key.startswith("asst-p-")
    assert actions == ["purchase.recorded"]
