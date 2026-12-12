"""Bug 13 (Round 3 Module 2): an amount in the answer to "cash or UPI?" must match the asked amount.

Root cause: the `awaiting == "method"` branch of dialogue.py read only the method and dropped
any amount, so "cash 100" in reply to "Was ₹200 paid in cash or by UPI?" recorded ₹200 cash.
It affected sales and repayments, in every language. The fix applies the rule the remainder
branch already used (Bug 8): a different amount means the question is asked again.
"""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.assistant.dialogue import MAX_RETRIES
from app.modules.assistant.locales import en, hi, te
from tests.assistant_helpers import Chat, business_snapshot, credit_sale, ledger_count, register_with_aliases

LOCALE = {"en": en, "hi": hi, "te": te}
SALE = {
    "en": "Ravi bought goods worth 500, paid 200",
    "hi": "रवि ने 500 का सामान लिया, 200 दिए",
    "te": "రవి 500 రూపాయల సరుకులు తీసుకున్నాడు, 200 ఇచ్చాడు",
}
PAYMENT = {"en": "Ravi paid 500", "hi": "रवि ने 500 दिए", "te": "రవి 500 ఇచ్చాడు"}
CASH = {"en": "cash", "hi": "नकद", "te": "నగదు"}


def rupees(paise: int) -> str:
    return f"₹{paise // 100}"


@pytest.fixture
def ravi(client: TestClient) -> dict[str, Any]:
    customer = register_with_aliases(client, "Ravi", "Teja", aliases=[("first", "रवि"), ("first", "రవి")])
    credit_sale(client, customer["id"], 2000)
    return customer


@pytest.mark.parametrize("language", ["en", "hi", "te"])
@pytest.mark.parametrize("reply_amount", ["100", "300", "500"])
def test_sale_method_answer_with_a_different_amount_is_asked_again(
    client: TestClient, db: Session, ravi: dict, language: str, reply_amount: str
) -> None:
    t = LOCALE[language]
    chat = Chat(client)
    chat.send(SALE[language])
    assert chat.reply.endswith(t.ask_method(rupees, 20_000))
    before = business_snapshot(db)
    db.rollback()
    chat.send(f"{CASH[language]} {reply_amount}")
    assert chat.action is None  # no preview built on a guessed amount
    assert chat.reply == "\n".join([t.DIDNT_UNDERSTAND, t.ask_method(rupees, 20_000)])
    assert business_snapshot(db) == before
    db.rollback()
    chat.send(CASH[language])  # a clear answer still works
    p = chat.action["preview"]
    assert (p["total_paise"], p["cash_paise"], p["upi_paise"], p["credit_paise"]) == (50_000, 20_000, 0, 30_000)


@pytest.mark.parametrize("language", ["en", "hi", "te"])
def test_sale_method_answer_with_the_same_amount_is_applied(client: TestClient, ravi: dict, language: str) -> None:
    chat = Chat(client)
    chat.send(SALE[language])
    chat.send("UPI 200")
    p = chat.action["preview"]
    assert (p["cash_paise"], p["upi_paise"], p["credit_paise"]) == (0, 20_000, 30_000)


@pytest.mark.parametrize("language", ["en", "hi", "te"])
def test_repayment_method_answer_with_a_different_amount_is_asked_again(
    client: TestClient, ravi: dict, language: str
) -> None:
    t = LOCALE[language]
    chat = Chat(client)
    chat.send(PAYMENT[language])
    assert chat.reply.endswith(t.ask_method(rupees, 50_000))
    chat.send(f"{CASH[language]} 100")
    assert chat.action is None
    assert chat.reply == "\n".join([t.DIDNT_UNDERSTAND, t.ask_method(rupees, 50_000)])
    chat.send(f"{CASH[language]} 500")  # the exact amount with the method is fine
    assert chat.action["preview"]["amount_paise"] == 50_000
    assert chat.action["preview"]["method"] == "cash"


def test_a_corrected_answer_still_needs_explicit_confirmation(client: TestClient, ravi: dict) -> None:
    chat = Chat(client)
    chat.send(PAYMENT["en"])
    chat.send("cash 100")
    chat.send("UPI")
    assert ledger_count(client) == 1  # only the seeded sale
    body = chat.send("yes")
    assert body["transaction"]["repayment_paise"] == 50_000
    assert body["transaction"]["repayment_method"] == "upi"
    assert ledger_count(client) == 2


def test_repeated_wrong_amounts_start_over_without_saving(client: TestClient, ravi: dict) -> None:
    chat = Chat(client)
    chat.send(SALE["en"])
    for _ in range(MAX_RETRIES + 1):
        chat.send("cash 100")
    assert chat.action is None
    assert en.START_OVER in chat.reply
    assert ledger_count(client) == 1
