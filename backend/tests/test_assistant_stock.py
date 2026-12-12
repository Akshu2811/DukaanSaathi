"""Round 3 Module 1: read-only stock questions in the chat, in English, Hindi and Telugu."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.assistant.nlu.requests import understand
from tests.api import new_shop
from tests.api import create_product, opening_stock
from tests.assistant_helpers import Chat, business_snapshot, credit_sale, legacy_product_alias, register_with_aliases


@pytest.fixture
def shelf(client: TestClient) -> dict[str, dict]:
    maggi = create_product(client, "Maggi", "packet", low_stock_threshold_milli=5000)
    rice = create_product(client, "Rice", "kg", low_stock_threshold_milli=10000)
    eggs = create_product(client, "Eggs", "piece")
    matches = create_product(client, "Matchbox", "box", track_stock=False)
    opening_stock(client, maggi["id"], 4000)
    opening_stock(client, rice["id"], 25500)
    client.post(f"/api/products/{maggi['id']}/aliases", json={"alias": "మ్యాగీ", "confirmed": True})
    client.post(f"/api/products/{maggi['id']}/aliases", json={"alias": "मैगी", "confirmed": True})
    return {"maggi": maggi, "rice": rice, "eggs": eggs, "matches": matches}


# --- Understanding (pure) -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "kind", "words"),
    [
        ("How many Maggi packets are left?", "stock", ["Maggi"]),
        ("How much rice is left?", "stock", ["Rice"]),
        ("Maggi stock?", "stock", ["Maggi"]),
        ("Parle-G stock", "stock", ["Parle-G"]),
        ("Is Maggi running low?", "stock", ["Maggi"]),
        ("Which products are running low?", "low_stock", []),
        ("What is out of stock?", "low_stock", []),
        ("Show stock", "stock", []),
        ("Maggi kitne bache hain?", "stock", ["Maggi"]),
        ("मैगी कितने बचे हैं?", "stock", ["मैगी"]),
        ("kaun sa saman kam hai?", "low_stock", []),
        ("कौन सा सामान कम है?", "low_stock", []),
        ("మ్యాగీ ఎన్ని మిగిలాయి?", "stock", ["మ్యాగీ"]),
        ("ఏ సరుకులు తక్కువగా ఉన్నాయి?", "low_stock", []),
    ],
)
def test_stock_questions_are_understood(text: str, kind: str, words: list[str]) -> None:
    parsed = understand(text)
    assert parsed.intent == "query"
    assert parsed.request.kind == kind
    assert parsed.request.product_words == words


@pytest.mark.parametrize(
    "text",
    [
        "How much does Ravi owe?",
        "Ravi ka baaki kitna bacha hai?",  # "bacha" with a debt word is a balance question
        "How much did I sell today?",
        "Ramesh took 2 kg rice for 90",  # an amount is never a question
        "nothing left",
        "Show Ravi's history",
    ],
)
def test_other_messages_are_not_stock_questions(text: str) -> None:
    request = understand(text).request
    assert request is None or request.kind not in ("stock", "low_stock")


def test_which_is_no_longer_read_as_a_customer_name() -> None:
    assert understand("Which products are running low?").first_name is None


# --- Answers -----------------------------------------------------------------------------


def test_stock_of_one_product(client: TestClient, shelf: dict) -> None:
    chat = Chat(client)
    body = chat.send("How many Maggi packets are left?")
    assert chat.reply == "Maggi: 4 packets in stock (low)."
    result = body["result"]
    assert result["type"] == "stock"
    assert result["products"] == [
        {
            "id": shelf["maggi"]["id"], "code": shelf["maggi"]["code"], "name": "Maggi", "unit": "packet",
            "track_stock": True, "stock_milli": 4000, "stock_status": "low", "low_stock_threshold_milli": 5000,
        }
    ]  # fmt: skip
    assert chat.action is None


def test_fractional_stock_is_shown_exactly(client: TestClient, shelf: dict) -> None:
    chat = Chat(client)
    chat.send("How much rice is left?")
    assert chat.reply == "Rice: 25.5 kg in stock."


def test_singular_and_plural_names_match(client: TestClient, shelf: dict) -> None:
    chat = Chat(client)
    chat.send("egg stock")
    assert chat.reply == "Eggs: out of stock."


def test_untracked_product(client: TestClient, shelf: dict) -> None:
    chat = Chat(client)
    chat.send("Matchbox stock")
    assert chat.reply == "Matchbox: stock is not tracked."


def test_low_stock_list(client: TestClient, shelf: dict) -> None:
    chat = Chat(client)
    body = chat.send("Which products are running low?")
    assert chat.reply.splitlines() == [
        "2 products are low or out of stock:",
        "Eggs: out of stock.",
        "Maggi: 4 packets in stock (low).",
    ]
    assert body["result"]["type"] == "low_stock"
    assert [p["name"] for p in body["result"]["products"]] == ["Eggs", "Maggi"]


def test_no_low_stock(client: TestClient) -> None:
    salt = create_product(client, "Salt", "kg", low_stock_threshold_milli=1000)
    opening_stock(client, salt["id"], 5000)
    chat = Chat(client)
    chat.send("Which products are running low?")
    assert chat.reply == "No products are running low."


def test_all_stock(client: TestClient, shelf: dict) -> None:
    chat = Chat(client)
    body = chat.send("Show stock")
    assert chat.reply.splitlines()[0] == "Stock of 3 products:"
    assert [p["name"] for p in body["result"]["products"]] == ["Eggs", "Maggi", "Rice"]


def test_no_products_yet(client: TestClient) -> None:
    chat = Chat(client)
    chat.send("Show stock")
    assert "No products have stock tracking yet" in chat.reply


def test_unknown_product_offers_suggestions_without_choosing(client: TestClient, shelf: dict) -> None:
    chat = Chat(client)
    body = chat.send("How many Magi packets are left?")
    assert chat.reply == 'I could not find a product called "Magi". Did you mean: Maggi?'
    assert body["result"]["products"] == []
    assert [s["name"] for s in body["result"]["suggestions"]] == ["Maggi"]


def test_a_shared_alias_lists_every_product(client: TestClient, db: Session) -> None:
    a = create_product(client, "Sona Masoori Rice", "kg")
    b = create_product(client, "Basmati Rice", "kg")
    # Since Day 2 the alias API refuses a shared alias; data saved earlier may still have one.
    client.post(f"/api/products/{a['id']}/aliases", json={"alias": "chawal", "confirmed": True})
    legacy_product_alias(db, b["id"], "chawal")
    opening_stock(client, a["id"], 10000)
    chat = Chat(client)
    body = chat.send("chawal stock?")
    assert chat.reply.splitlines()[0] == 'More than one product is called "Chawal":'
    assert {p["name"] for p in body["result"]["products"]} == {"Sona Masoori Rice", "Basmati Rice"}


def test_hindi_and_telugu_answers_use_aliases(client: TestClient, shelf: dict) -> None:
    chat = Chat(client)
    chat.send("मैगी कितने बचे हैं?")
    assert chat.reply == "Maggi: 4 पैकेट बचे हैं (कम)।"
    chat.send("మ్యాగీ ఎన్ని మిగిలాయి?")
    assert chat.reply == "Maggi: 4 ప్యాకెట్లు మిగిలాయి (తక్కువ)."


def test_romanized_hindi_question(client: TestClient, shelf: dict) -> None:
    chat = Chat(client)
    chat.send("Maggi kitne bache hain?", language="hi")
    assert chat.reply == "Maggi: 4 पैकेट बचे हैं (कम)।"


def test_inactive_products_are_not_answered(client: TestClient, shelf: dict) -> None:
    client.patch(f"/api/products/{shelf['rice']['id']}", json={"is_active": False})
    chat = Chat(client)
    chat.send("How much rice is left?")
    assert chat.reply.startswith('I could not find a product called "Rice".')


def test_stock_questions_change_nothing(client: TestClient, db: Session, shelf: dict) -> None:
    before = business_snapshot(db)
    chat = Chat(client)
    for text in ("How many Maggi packets are left?", "Which products are running low?", "Show stock", "Magi stock"):
        chat.send(text)
    assert business_snapshot(db) == before


def test_a_stock_question_during_a_sale_keeps_the_sale(client: TestClient, shelf: dict) -> None:
    customer = register_with_aliases(client, "Ravi", "Kumar")
    credit_sale(client, customer["id"], 100)
    chat = Chat(client)
    chat.send("Ravi Kumar bought goods for 500, paid 200")
    assert "cash or by UPI" in chat.reply
    chat.send("How many Maggi packets are left?")
    lines = chat.reply.splitlines()
    assert lines[0] == "Maggi: 4 packets in stock (low)."
    assert "still waiting" in chat.reply
    assert "cash or by UPI" in chat.reply  # the sale's question is asked again
    chat.send("cash")
    assert chat.action is not None
    assert chat.action["preview"]["cash_paise"] == 20000


def test_a_stock_question_while_a_preview_waits_keeps_the_preview(client: TestClient, shelf: dict) -> None:
    chat = Chat(client)
    chat.send("cash sale of 120")
    action_id = chat.action_id
    chat.send("Show stock")
    assert chat.action is not None and chat.action_id == action_id
    saved = chat.confirm(action_id)
    assert saved["transaction"]["total_paise"] == 12000


def test_stock_answers_are_scoped_to_the_shop(client: TestClient, shelf: dict) -> None:
    other = new_shop(client, "Second Shop")
    chat = Chat(client, shop=other)
    body = chat.send("How many Maggi packets are left?")
    assert body["result"]["products"] == [] and body["result"]["suggestions"] == []
    chat.send("Which products are running low?")
    assert chat.reply == "No products are running low."
