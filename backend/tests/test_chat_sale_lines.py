"""Round 3 Module 2 in the chat: product lines on sales (exact product + one quantity only) and
purchase messages (they start a chat purchase; never turned into a sale)."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.modules.assistant.locales import en, hi, te
from tests.api import create_product, opening_stock, stock
from tests.assistant_helpers import Chat, business_snapshot, register_with_aliases

LOCALE = {"en": en, "hi": hi, "te": te}


@pytest.fixture
def rice(client: TestClient) -> dict:
    product = create_product(client, "Rice", "kg")
    opening_stock(client, product["id"], 10_000)
    return product


def sale_line_count(db: Session) -> int:
    try:
        return int(db.execute(text("SELECT COUNT(*) FROM sale_lines")).scalar_one())
    finally:
        db.rollback()


def test_named_product_and_quantity_add_a_line_and_need_a_yes(client: TestClient, db: Session, rice: dict) -> None:
    chat = Chat(client)
    chat.send("cash sale of 2 kg rice for 120")
    preview = chat.action["preview"]
    assert preview["total_paise"] == 12_000
    item = preview["lines"][0]
    assert (item["product"]["name"], item["quantity_milli"], item["stock_after_milli"]) == ("Rice", 2_000, 8_000)
    assert "Item: Rice 2 kg (stock after 8 kg)" in chat.reply
    assert sale_line_count(db) == 0 and stock(client, rice["id"]) == 10_000  # nothing before yes
    body = chat.send("yes")
    assert body["transaction"]["total_paise"] == 12_000
    assert sale_line_count(db) == 1 and stock(client, rice["id"]) == 8_000


def test_credit_sale_with_a_product_line(client: TestClient, rice: dict) -> None:
    register_with_aliases(client, "Ramesh", "Kumar")
    chat = Chat(client)
    chat.send("Ramesh Kumar 2.5 kg rice 150")
    assert chat.reply == en.ASK_TOTAL_UNCLEAR  # the Round 2 question; the line waits in the task
    chat.send("150")
    chat.send("nothing paid")
    preview = chat.action["preview"]
    assert (preview["credit_paise"], preview["lines"][0]["quantity_milli"]) == (15_000, 2_500)
    chat.send("yes")
    assert stock(client, rice["id"]) == 7_500


def test_unknown_product_stays_a_round_2_sale(client: TestClient, db: Session, rice: dict) -> None:
    chat = Chat(client)
    chat.send("cash sale 2 kg sugar 90")
    assert "lines" not in chat.action["preview"]
    assert "lines" not in chat.action.get("payload", {})
    chat.send("yes")
    assert sale_line_count(db) == 0 and stock(client, rice["id"]) == 10_000


def test_no_quantity_means_no_line(client: TestClient, db: Session, rice: dict) -> None:
    chat = Chat(client)
    chat.send("cash sale rice 120")
    assert "lines" not in chat.action["preview"]


def test_not_enough_stock_is_refused_and_saves_nothing(client: TestClient, db: Session, rice: dict) -> None:
    before = business_snapshot(db)
    db.rollback()
    chat = Chat(client)
    chat.send("cash sale of 12 kg rice for 700")
    assert chat.action is None
    assert "Only 10 kg of Rice is in stock" in chat.reply
    assert business_snapshot(db) == before and stock(client, rice["id"]) == 10_000


def test_round_2_cash_sale_payload_is_unchanged(client: TestClient) -> None:
    chat = Chat(client)
    chat.send("cash sale of 120")
    assert "lines" not in chat.action["preview"]
    assert chat.send("yes")["transaction"]["total_paise"] == 12_000


@pytest.mark.parametrize(
    ("message", "language"),
    [
        ("I bought 24 Maggi packets for 300 from Sharma Traders", "en"),
        ("restocked rice 2000", "en"),
        ("मैंने शर्मा जी से 20 किलो चावल 1000 में खरीदा", "hi"),
        ("నేను హోల్‌సేల్ నుండి 10 కేజీల బియ్యం 600 కి కొన్నాను", "te"),
    ],
)
def test_purchase_messages_start_a_chat_purchase_and_save_nothing_yet(
    client: TestClient, db: Session, rice: dict, message: str, language: str
) -> None:
    """Since the approved chat purchases (pending_purchases), a purchase message starts a purchase
    that asks for what is missing. It is never turned into a sale and nothing is saved yet."""
    before = business_snapshot(db)
    db.rollback()
    chat = Chat(client)
    body = chat.send(message, language=language)
    assert chat.step == "collecting" and chat.action is None and body["transaction"] is None
    assert chat.last.get("pending_purchase") is None
    assert business_snapshot(db) == before and stock(client, rice["id"]) == 10_000


@pytest.mark.parametrize(
    ("message", "language"),
    [
        ("cash sale of 3 Maggi packets for 15 each", "en"),
        ("cash sale 2 kg rice 60 per kg", "en"),
        ("नकद बिक्री 3 पैकेट मैगी 15 रुपये प्रति पैकेट", "hi"),
        ("నగదు అమ్మకం 3 ప్యాకెట్లు మ్యాగీ 15 రూపాయల చొప్పున", "te"),
    ],
)
def test_a_unit_price_is_never_taken_as_the_total(client: TestClient, db: Session, rice: dict, message: str, language: str) -> None:
    """L3: "for 15 each" is a unit price. The assistant asks for the total; it neither previews
    ₹15 as the total nor multiplies on the shopkeeper's behalf."""
    chat = Chat(client)
    chat.send(message, language=language)
    assert chat.action is None
    assert chat.reply == LOCALE[language].ASK_TOTAL_UNCLEAR
    assert sale_line_count(db) == 0


def test_after_a_unit_price_the_stated_total_is_used_with_the_line(client: TestClient, rice: dict) -> None:
    chat = Chat(client)
    chat.send("cash sale 2 kg rice 60 per kg")
    chat.send("120")
    assert chat.reply == en.ASK_PAID  # the Round 2 question once the roles started unclear
    chat.send("120 cash")
    preview = chat.action["preview"]
    assert preview["total_paise"] == 12_000
    assert preview["lines"][0]["quantity_milli"] == 2_000
    assert preview["lines"][0]["line_total_paise"] == 12_000
