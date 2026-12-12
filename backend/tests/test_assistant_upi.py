"""Milestone 2U: UPI in the chat, in English, Hindi and Telugu.

UPI is what the shopkeeper declares; the assistant never claims it was verified. A payment
whose method was not said is asked about ("cash or UPI?"), never assumed. Every sale and
payment still needs its own explicit confirmation, and a correction makes a new preview."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.assistant import pending
from app.modules.assistant.locales import en, hi, te
from tests.api import balance
from tests.assistant_helpers import Chat, business_snapshot, credit_sale, ledger_count, register_with_aliases
from tests.conftest import FakeClock


def rupees(paise: int) -> str:
    return f"₹{paise // 100}"  # the amounts in these tests have no digit grouping


@pytest.fixture
def ravi(client: TestClient) -> dict[str, Any]:
    customer = register_with_aliases(
        client, "Ravi", "Teja", aliases=[("first", "रवि"), ("first", "రవి")]
    )
    credit_sale(client, customer["id"], 2000)  # owes ₹2,000
    return customer


def split(chat: Chat) -> tuple[int, int, int, int]:
    p = chat.action["preview"]
    return p["total_paise"] // 100, p["cash_paise"] // 100, p["upi_paise"] // 100, p["credit_paise"] // 100


# --- Sales ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "language", "note"),
    [
        ("Ravi bought goods worth 1000, paid 400 through UPI and 300 cash. Keep 300 as credit.", "en", en.UPI_NOTE),
        ("रवि ने 1000 का सामान लिया, 400 UPI से दिए, 300 नकद दिए और बाकी उधार।", "hi", hi.UPI_NOTE),
        ("రవి 1000 రూపాయల సరుకులు తీసుకున్నాడు. 400 UPI ద్వారా, 300 నగదు ఇచ్చాడు. మిగతాది బాకీగా పెట్టు.", "te", te.UPI_NOTE),
    ],
)
def test_three_way_sale(client: TestClient, db: Session, ravi: dict, text: str, language: str, note: str) -> None:
    before = business_snapshot(db)
    chat = Chat(client)
    chat.send(text)
    assert chat.last["language"] == language
    assert split(chat) == (1000, 300, 400, 300)
    assert note in chat.reply  # UPI is declared, never claimed as verified
    assert business_snapshot(db)["transactions"] == before["transactions"]  # nothing saved yet
    body = chat.send({"en": "yes", "hi": "हाँ", "te": "అవును"}[language])
    tx = body["transaction"]
    assert (tx["total_paise"], tx["cash_paise"], tx["upi_paise"], tx["credit_paise"]) == (100_000, 30_000, 40_000, 30_000)
    assert ledger_count(client) == 2  # the seeded sale + exactly one new row
    assert balance(client, ravi["id"]) == 230_000


def test_record_cash_and_upi_for_a_customer_asks_the_total(client: TestClient, ravi: dict) -> None:
    register_with_aliases(client, "Suresh", "Reddy")
    chat = Chat(client)
    chat.send("Record 250 cash and 150 UPI for Suresh.")
    assert chat.reply == en.ASK_TOTAL  # an incomplete breakdown is asked, not invented
    chat.send("400")
    assert split(chat) == (400, 250, 150, 0)


def test_upi_only_walk_in_sale(client: TestClient) -> None:
    chat = Chat(client)
    chat.send("UPI sale 300")
    assert chat.action["preview"]["customer"] is None
    assert split(chat) == (300, 0, 300, 0)


@pytest.mark.parametrize(
    ("text", "reply", "expected"),
    [
        ("Ravi bought goods for 500, paid 200", "UPI", (500, 0, 200, 300)),
        ("Ravi bought goods for 500, paid 200", "cash", (500, 200, 0, 300)),
        ("रवि ने 500 का सामान लिया, 200 दिए", "UPI से", (500, 0, 200, 300)),
        ("రవి 500 సరుకులు తీసుకున్నాడు, 200 ఇచ్చాడు", "నగదు", (500, 200, 0, 300)),
    ],
)
def test_paid_without_a_method_is_asked(
    client: TestClient, ravi: dict, text: str, reply: str, expected: tuple[int, int, int, int]
) -> None:
    chat = Chat(client)
    chat.send(text)
    assert chat.action is None  # never silently cash
    assert chat.step == "collecting"
    chat.send(reply)
    assert split(chat) == expected


def test_unclear_method_answer_is_asked_again(client: TestClient, ravi: dict) -> None:
    chat = Chat(client)
    chat.send("Ravi bought goods for 500, paid 200")
    chat.send("maybe")
    assert chat.action is None
    assert en.DIDNT_UNDERSTAND in chat.reply
    assert en.ask_method(rupees, 20_000) in chat.reply


def test_a_remainder_is_asked_not_assumed(client: TestClient, ravi: dict) -> None:
    chat = Chat(client)
    chat.send("Ravi bought goods for 1000, 400 cash, 300 udhaar")
    assert chat.reply == en.ask_method(rupees, 30_000)
    chat.send("UPI")
    assert split(chat) == (1000, 400, 300, 300)


# --- Repayments -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "language"),
    [
        ("Ravi paid 500 through UPI towards his pending balance.", "en"),
        ("रवि ने अपने पुराने उधार में से 500 UPI से दिए।", "hi"),
        ("రవి పాత బాకీలో 500 UPI ద్వారా చెల్లించాడు.", "te"),
    ],
)
def test_upi_repayment(client: TestClient, ravi: dict, text: str, language: str) -> None:
    chat = Chat(client)
    chat.send(text)
    assert chat.last["language"] == language
    action = chat.action
    assert action["kind"] == "repayment"
    assert (action["preview"]["amount_paise"], action["preview"]["method"]) == (50_000, "upi")
    assert ledger_count(client) == 1
    tx = chat.confirm()["transaction"]
    assert (tx["repayment_paise"], tx["repayment_method"]) == (50_000, "upi")
    assert balance(client, ravi["id"]) == 150_000


@pytest.mark.parametrize(
    ("text", "language", "reply", "method"),
    [
        ("Ravi paid 500", "en", "UPI", "upi"),
        ("Ravi paid 500", "en", "cash", "cash"),
        ("रवि ने 500 चुकाए", "hi", "UPI", "upi"),
        ("రవి 500 కట్టాడు", "te", "నగదు", "cash"),
    ],
)
def test_repayment_method_is_asked(
    client: TestClient, ravi: dict, text: str, language: str, reply: str, method: str
) -> None:
    chat = Chat(client)
    chat.send(text)
    locale = {"en": en, "hi": hi, "te": te}[language]
    assert chat.reply == locale.ask_method(rupees, 50_000)
    assert chat.action is None
    chat.send(reply)
    assert chat.action["preview"]["method"] == method
    assert chat.last["language"] == language


def test_saved_payment_message_names_the_method(client: TestClient, ravi: dict) -> None:
    chat = Chat(client)
    chat.send("Ravi paid 500 by UPI")
    chat.send("yes")
    assert "Saved the payment by UPI" in chat.reply


# --- Corrections and confirmation -------------------------------------------------------


def test_correcting_the_upi_amount_makes_a_new_preview(client: TestClient, ravi: dict) -> None:
    chat = Chat(client)
    chat.send("Ravi bought goods worth 1000, paid 400 through UPI and 300 cash. Keep 300 as credit.")
    old = chat.action_id
    chat.send("UPI was 500")
    assert en.CORRECTED in chat.reply
    assert chat.action_id != old
    assert split(chat) == (1000, 300, 500, 200)  # the udhaar is worked out again
    assert chat.confirm(old, expect=409)["error"]["code"] == "ACTION_SUPERSEDED"
    assert ledger_count(client) == 1  # nothing saved by the correction
    chat.confirm()
    assert ledger_count(client) == 2


def test_correcting_the_method_moves_the_amount(client: TestClient, ravi: dict) -> None:
    chat = Chat(client)
    chat.send("Ravi bought goods for 500, 200 cash")
    chat.send("no wait, it was UPI")
    assert split(chat) == (500, 0, 200, 300)


def test_correcting_a_repayment_method(client: TestClient, ravi: dict) -> None:
    chat = Chat(client)
    chat.send("Ravi paid 500 cash")
    chat.send("it was UPI")
    assert chat.action["preview"]["method"] == "upi"
    chat.send("actually 300")
    assert (chat.action["preview"]["amount_paise"], chat.action["preview"]["method"]) == (30_000, "upi")


def test_ambiguous_method_correction_asks_for_the_amount(client: TestClient, ravi: dict) -> None:
    chat = Chat(client)
    chat.send("Ravi bought goods for 500, 200 cash and 100 UPI")
    action = chat.action_id
    chat.send("it was UPI")  # which amount? never guessed
    assert chat.reply == en.CORRECTION_HINT
    assert chat.action_id == action


def test_declining_saves_nothing(client: TestClient, db: Session, ravi: dict) -> None:
    before = business_snapshot(db)
    chat = Chat(client)
    chat.send("Ravi paid 500 by UPI")
    chat.send("no")
    assert chat.reply == en.CANCELLED
    after = business_snapshot(db)
    assert after["transactions"] == before["transactions"]


def test_confirming_one_never_confirms_another(client: TestClient, ravi: dict) -> None:
    chat = Chat(client)
    chat.send("Ravi paid 500 by UPI")
    first = chat.action_id
    chat.send("Ravi bought goods for 300, paid 300 by UPI")  # a new request replaces it
    second = chat.action_id
    assert second != first
    chat.send("yes")
    rows = client.get("/api/ledger/transactions").json()
    assert len(rows) == 2 and rows[0]["kind"] == "sale" and rows[0]["upi_paise"] == 30_000
    assert chat.confirm(first, expect=409)["error"]["code"] == "ACTION_SUPERSEDED"


def test_preview_saved_before_2u_still_confirms_as_cash(
    client: TestClient, db: Session, ravi: dict, clock: FakeClock
) -> None:
    """A pending action created by 2B/2C has no upi_paise or method in its payload."""
    chat = Chat(client)
    action = pending.create(
        db,
        shop_id=1,
        conversation_id=chat.id,
        kind="repayment",
        payload={"customer_id": ravi["id"], "amount_paise": 10_000, "note": None, "identity_confirmed": False},
        preview={"customer": None, "amount_paise": 10_000, "method": "cash",
                 "balance_before_paise": 200_000, "balance_after_paise": 190_000},
        evidence={"repayment": {"paise": 10_000, "source": "explicit", "text": "paid 100"}},
        now=clock(),
        ttl_seconds=600,
    )
    db.commit()
    tx = chat.confirm(action.id)["transaction"]
    assert (tx["repayment_paise"], tx["repayment_method"]) == (10_000, "cash")


def test_stored_repayment_preview_without_any_method_is_refused_not_saved_as_cash(
    client: TestClient, db: Session, ravi: dict, clock: FakeClock
) -> None:
    """QA D-01 (Day 2): if neither the payload nor the preview the shopkeeper saw names a method,
    confirming saves nothing."""
    chat = Chat(client)
    before = ledger_count(client)
    action = pending.create(
        db,
        shop_id=1,
        conversation_id=chat.id,
        kind="repayment",
        payload={"customer_id": ravi["id"], "amount_paise": 10_000, "note": None, "identity_confirmed": False},
        preview={"customer": None, "amount_paise": 10_000,
                 "balance_before_paise": 200_000, "balance_after_paise": 190_000},
        evidence={"repayment": {"paise": 10_000, "source": "explicit", "text": "paid 100"}},
        now=clock(),
        ttl_seconds=600,
    )
    db.commit()
    response = chat.confirm(action.id)
    assert response["transaction"] is None and response["result"] is None
    assert response["conversation"]["turns"][-1]["text"] == "A payment is either cash or UPI."
    assert response["conversation"]["pending_action"] is None
    assert ledger_count(client) == before
    assert balance(client, ravi["id"]) == 200_000
