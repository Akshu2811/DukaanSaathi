"""L2 in the chat: expense language starts an expense (Module 3; in Module 2 it got a "not
supported yet" reply) and mixed signals are asked about. Neither ever becomes a sale, and nothing
is saved without an explicit yes (Round 3 Module 2 safeguards 2 and 4)."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.assistant import replies
from app.modules.assistant.locales import en, hi, te
from tests.assistant_helpers import Chat, business_snapshot, register_with_aliases

LOCALE = {"en": en, "hi": hi, "te": te}


@pytest.mark.parametrize(
    ("text", "language", "amount"),
    [
        ("Record 500 as electricity expense", "en", 50_000),
        ("paid rent 5000", "en", 500_000),
        ("बिजली का बिल 800", "hi", 80_000),
        ("किराया 5000 दिया", "hi", 500_000),
        ("అద్దె 5000 కట్టాను", "te", 500_000),
    ],
)
def test_expenses_are_never_sales_and_save_nothing_before_yes(
    client: TestClient, db: Session, text: str, language: str, amount: int
) -> None:
    before = business_snapshot(db)
    db.rollback()
    chat = Chat(client)
    body = chat.send(text, language=language)
    # Module 3: an expense starts; no method was said, so it is asked for (never assumed).
    assert chat.reply == LOCALE[language].expense_ask_method(replies.rupees, amount)
    assert chat.last["step"] == "collecting"
    assert chat.action is None and body["transaction"] is None  # never a sale
    assert business_snapshot(db) == before


@pytest.mark.parametrize(
    ("text", "language"),
    [
        ("I bought 20 bags and sold 5 to Ramesh for 100", "en"),
        ("paid supplier 500", "en"),
        ("मैंने 20 बोरी खरीदे और रमेश को 5 बेचे", "hi"),
        ("సప్లయర్ కి 500 ఇచ్చాను", "te"),
    ],
)
def test_ambiguous_entries_are_asked_about_and_save_nothing(
    client: TestClient, db: Session, text: str, language: str
) -> None:
    register_with_aliases(client, "Ramesh", "Kumar")
    before = business_snapshot(db)
    db.rollback()
    chat = Chat(client)
    chat.send(text, language=language)
    assert chat.reply == LOCALE[language].AMBIGUOUS_ENTRY
    assert chat.action is None
    assert business_snapshot(db) == before


def test_an_expense_during_a_sale_is_never_added_to_the_sale(client: TestClient, db: Session) -> None:
    """Module 3: like a purchase, an expense message replaces the sale being entered (the sale's
    amounts are never mixed with the expense). Nothing is saved without a yes."""
    register_with_aliases(client, "Ravi", "Teja")
    chat = Chat(client)
    chat.send("Ravi Teja bought goods for 500, paid 200")
    chat.send("electricity bill 800 expense")
    assert chat.reply == en.expense_ask_method(replies.rupees, 80_000)
    chat.send("cash")
    assert chat.action is None and chat.last["pending_expense"]["preview"]["amount_paise"] == 80_000
    assert business_snapshot(db)["transactions"] == []


def test_an_ambiguous_message_while_a_preview_waits_keeps_the_preview(client: TestClient) -> None:
    chat = Chat(client)
    chat.send("cash sale of 120")
    action_id = chat.action_id
    chat.send("paid supplier 500")
    assert chat.action is not None and chat.action_id == action_id
    assert chat.confirm(action_id)["transaction"]["total_paise"] == 12_000


def test_ramesh_500_keeps_its_round_2_flow_and_needs_a_yes(client: TestClient, db: Session) -> None:
    """Safeguard 1: "Ramesh 500" behaves exactly as in Round 2. The amount's role is unclear, so
    the assistant asks; it never assumes. Nothing is saved until an explicit yes."""
    register_with_aliases(client, "Ramesh", "Kumar")
    chat = Chat(client)
    chat.send("Ramesh 500")
    assert chat.reply == en.ASK_TOTAL_UNCLEAR
    chat.send("500")
    assert chat.reply == en.ASK_PAID
    chat.send("nothing paid")
    p = chat.action["preview"]
    assert (p["total_paise"], p["cash_paise"], p["upi_paise"], p["credit_paise"]) == (50_000, 0, 0, 50_000)
    assert business_snapshot(db)["transactions"] == []
    db.rollback()
    assert chat.send("yes")["transaction"]["credit_paise"] == 50_000
