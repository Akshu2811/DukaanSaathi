"""Customer payments (repayments) through the chat in English, Hindi and Telugu."""

import threading
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.modules.assistant import service
from app.modules.assistant.locales import en, hi, te
from tests.api import balance
from tests.assistant_helpers import Chat, credit_sale, ledger_count, register_with_aliases
from tests.conftest import FakeClock


@pytest.fixture
def ramesh(client: TestClient) -> dict[str, Any]:
    customer = register_with_aliases(
        client,
        "Ramesh",
        "Kumar",
        aliases=[("first", "రమేష్"), ("first", "रमेश")],
    )
    credit_sale(client, customer["id"], 500)  # owes ₹500
    return customer


def repayment_rows(client: TestClient) -> list[dict]:
    return [t for t in client.get("/api/ledger/transactions?limit=200").json() if t["kind"] == "repayment"]


@pytest.mark.parametrize(
    ("message", "method_reply", "yes", "language", "check", "saved"),
    [
        # A payment word alone ("paid", "चुकाए", "కట్టాడు") does not say cash or UPI: asked (2U).
        ("Ramesh paid 200", "cash", "yes", "en", en.CHECK_PAYMENT, "Saved the payment in cash"),
        ("Ramesh repaid 200 cash", None, "ok", "en", en.CHECK_PAYMENT, "Saved the payment in cash"),
        ("रमेश ने 200 रुपये चुकाए", "नकद", "हाँ", "hi", hi.CHECK_PAYMENT, "भुगतान सेव हो गया"),
        ("Ramesh ne 200 rupaye wapas kiye", "nakad", "haan", "hi", hi.CHECK_PAYMENT, "भुगतान सेव हो गया"),
        ("రమేష్ 200 కట్టాడు", "నగదు", "అవును", "te", te.CHECK_PAYMENT, "చెల్లింపు సేవ్ అయింది"),
        ("రమేష్ అప్పు 200 తీర్చాడు", "నగదు", "సరే", "te", te.CHECK_PAYMENT, "చెల్లింపు సేవ్ అయింది"),
    ],
)
def test_repayment_conversations(
    client: TestClient,
    ramesh: dict,
    message: str,
    method_reply: str | None,
    yes: str,
    language: str,
    check: str,
    saved: str,
) -> None:
    chat = Chat(client)
    chat.send(message)
    assert chat.last["language"] == language
    if method_reply is not None:
        assert chat.action is None  # never assumed to be cash
        locale = {"en": en, "hi": hi, "te": te}[language]
        assert chat.reply == locale.ask_method(lambda p: f"₹{p // 100}", 20_000)
        chat.send(method_reply)
        assert chat.last["language"] == language
    action = chat.action
    assert action["kind"] == "repayment"
    assert action["preview"]["amount_paise"] == 20_000
    assert action["preview"]["method"] == "cash"
    assert (action["preview"]["balance_before_paise"], action["preview"]["balance_after_paise"]) == (50_000, 30_000)
    assert check in chat.reply
    assert repayment_rows(client) == []  # nothing saved before confirmation

    body = chat.send(yes)
    assert body["transaction"]["kind"] == "repayment"
    assert body["transaction"]["repayment_paise"] == 20_000
    assert saved in chat.reply
    assert len(repayment_rows(client)) == 1
    assert balance(client, ramesh["id"]) == 30_000


def test_overpayment_is_rejected_and_the_amount_asked_again(client: TestClient, ramesh: dict) -> None:
    chat = Chat(client)
    chat.send("Ramesh paid 800")
    assert chat.action is None
    assert "owes only ₹500" in chat.reply  # explained before asking cash or UPI
    assert chat.step == "collecting"
    chat.send("500")
    assert chat.reply == en.ask_method(lambda p: f"₹{p // 100}", 50_000)
    chat.send("cash")
    assert chat.action["preview"]["balance_after_paise"] == 0
    assert repayment_rows(client) == []
    chat.confirm()
    assert balance(client, ramesh["id"]) == 0


def test_overpayment_in_telugu_and_hindi(client: TestClient, ramesh: dict) -> None:
    chat = Chat(client)
    chat.send("రమేష్ 800 కట్టాడు")
    assert "₹500 మాత్రమే" in chat.reply
    chat = Chat(client)
    chat.send("रमेश ने 800 रुपये चुकाए")
    assert "सिर्फ़ ₹500 बकाया" in chat.reply
    assert repayment_rows(client) == []


def test_payment_without_a_balance(client: TestClient) -> None:
    register_with_aliases(client, "Mahesh", "Babu")
    chat = Chat(client)
    chat.send("Mahesh paid 100")
    assert "doesn't owe anything" in chat.reply
    assert chat.action is None
    assert chat.step == "idle"


@pytest.mark.parametrize(
    ("message", "language", "note"),
    [
        ("Ramesh paid 200 by gpay", "en", en.UPI_NOTE),
        ("रमेश ने 200 फोनपे से दिए", "hi", hi.UPI_NOTE),
        ("రమేష్ 200 ఫోన్ పే లో కట్టాడు", "te", te.UPI_NOTE),
    ],
)
def test_upi_payments_are_recorded_as_upi_never_cash(
    client: TestClient, ramesh: dict, message: str, language: str, note: str
) -> None:
    chat = Chat(client)
    chat.send(message)
    assert chat.last["language"] == language
    assert chat.action["preview"]["method"] == "upi"
    assert note in chat.reply  # declared by the shopkeeper, not verified
    assert repayment_rows(client) == []
    chat.confirm()
    [row] = repayment_rows(client)
    assert (row["repayment_method"], row["repayment_paise"]) == ("upi", 20_000)
    assert balance(client, ramesh["id"]) == 30_000


def test_ambiguous_payment_amount_is_asked(client: TestClient, ramesh: dict) -> None:
    chat = Chat(client)
    chat.send("Ramesh paid 200 and 300")
    assert chat.reply == en.ASK_REPAYMENT_UNCLEAR
    chat.send("200")
    # 300 was mentioned but is not the payment: never silently ignored.
    assert chat.action is None
    assert "not sure what ₹300 was for" in chat.reply


def test_payment_needs_a_customer(client: TestClient, ramesh: dict) -> None:
    chat = Chat(client)
    chat.send("payment of 200 received")
    assert chat.reply in (en.ASK_PAYER, en.ASK_CUSTOMER) or "Who" in chat.reply or "Which" in chat.reply


def test_shared_first_name_payment_uses_cards(client: TestClient, ramesh: dict) -> None:
    other = register_with_aliases(client, "Ramesh", "Reddy")
    credit_sale(client, other["id"], 100)
    chat = Chat(client)
    chat.send("Ramesh paid 50 cash")
    assert chat.last["offer"]["type"] == "candidate"
    chat.select("candidate", other["id"])
    assert chat.action["preview"]["customer"]["id"] == other["id"]
    chat.confirm()
    assert balance(client, other["id"]) == 5_000
    assert balance(client, ramesh["id"]) == 50_000


def test_namesake_payment_needs_verification(client: TestClient, ramesh: dict) -> None:
    second = register_with_aliases(client, "Ramesh", "Kumar", "9876543210")
    credit_sale(client, second["id"], 300)
    chat = Chat(client)
    chat.send("Ramesh Kumar paid 100 cash")
    chat.select("candidate", second["id"])
    assert chat.step == "verifying"
    assert chat.action is None
    chat.select("verify_namesake", second["id"])
    chat.confirm()
    assert balance(client, second["id"]) == 20_000


def test_payment_cancel_and_expiry(client: TestClient, ramesh: dict, clock: FakeClock, db: Session) -> None:
    chat = Chat(client)
    chat.send("Ramesh paid 200 cash")
    chat.cancel()
    chat.send("Ramesh paid 100 cash")
    action = chat.action_id
    clock.set("2026-11-28T06:20:00")
    assert chat.confirm(action, expect=409)["error"]["code"] == "ACTION_EXPIRED"
    assert repayment_rows(client) == []
    status = db.execute(text("SELECT status FROM pending_actions WHERE id = :id"), {"id": action}).scalar_one()
    db.rollback()
    assert status == "expired"


def test_repeated_payment_confirmation_saves_once(client: TestClient, ramesh: dict) -> None:
    chat = Chat(client)
    chat.send("Ramesh paid 200 cash")
    action = chat.action_id
    first = chat.confirm(action)
    second = chat.confirm(action)
    assert (first["replayed"], second["replayed"]) == (False, True)
    assert second["transaction"]["id"] == first["transaction"]["id"]
    assert len(repayment_rows(client)) == 1


def test_concurrent_payment_confirmations_create_one_row(
    client: TestClient, ramesh: dict, app: FastAPI, clock: FakeClock
) -> None:
    chat = Chat(client)
    chat.send("Ramesh paid 200 cash")
    action = chat.action_id
    barrier = threading.Barrier(10)
    ids: list[int] = []
    errors: list[BaseException] = []
    lock = threading.Lock()

    def confirm() -> None:
        with app.state.session_factory() as db:
            barrier.wait()
            try:
                result = service.handle_confirm(db, 1, action, clock(), 600)
                with lock:
                    ids.append(result.transaction.id)
            except BaseException as exc:  # pragma: no cover
                with lock:
                    errors.append(exc)

    threads = [threading.Thread(target=confirm) for _ in range(10)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)
    assert errors == []
    assert len(set(ids)) == 1 and len(ids) == 10
    assert len(repayment_rows(client)) == 1
    assert balance(client, ramesh["id"]) == 30_000
    assert ledger_count(client) == 2  # the seeded sale + one payment
