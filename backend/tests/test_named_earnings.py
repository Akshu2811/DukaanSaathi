"""UTC-02 (13 Dec 2026): "How much does Srinivas earn?" (and "How much did Ramesh sell?") was
answered with the shop's daily summary.

A question that names a person is about that person. The shop keeps no record of anyone's
earnings, so the customer is looked up by exact match (as for every question): an unknown name
gets the ordinary "couldn't find" reply, a known customer gets a reply saying what can be asked
instead. The shop's figures are never the answer. "How much did we / my shop earn?" names no one
and is still the shop's sales question.
"""

from fastapi.testclient import TestClient

from tests.api import register
from tests.assistant_helpers import Chat, credit_sale, ledger_count
from app.modules.assistant.nlu.requests import understand


def test_a_named_earn_question_is_about_the_person() -> None:
    for text, names in (
        ("How much does Srinivas earn?", ["Srinivas"]),
        ("How much Srinivas earns?", ["Srinivas"]),
        ("How much did Srinivas earn today?", ["Srinivas"]),
        ("How much did Ravi Kumar earn?", ["Ravi", "Kumar"]),
    ):
        parsed = understand(text)
        assert parsed.intent == "query", text
        assert (parsed.request.kind, parsed.request.names) == ("earnings", names), text


def test_an_earn_question_naming_no_one_is_still_the_shop_sales_question() -> None:
    for text in ("How much did we earn?", "How much did we earn today?", "What are my earnings today?"):
        assert understand(text).request.kind == "summary", text
    for text in ("How much did my shop earn this week?", "What did we earn this week?", "What were my earnings this week?"):
        request = understand(text).request
        assert (request.kind, request.topic, request.period) == ("brain", "sales", "week"), text
    # Shop and period words are never taken for a person's name.
    for text in ("What did we earn last month?", "How much did my shop earn yesterday?"):
        request = understand(text).request
        assert request is None or request.kind != "earnings", text
    # Unchanged neighbours.
    assert understand("How much did I sell today?").request.kind == "summary"
    assert understand("How much does Ramesh owe?").request.kind == "balance"


def test_unknown_name_gets_the_not_found_reply_never_the_summary(client: TestClient) -> None:
    before = ledger_count(client)
    chat = Chat(client)
    body = chat.send("How much does Srinivas earn?")
    assert "couldn't find a customer named Srinivas" in chat.reply
    assert "Today" not in chat.reply and "collected" not in chat.reply
    assert body.get("result") is None
    assert chat.action is None
    assert ledger_count(client) == before


def test_known_customer_gets_what_can_be_asked_instead(client: TestClient) -> None:
    ravi = register(client, "Ravi", "Kumar")
    credit_sale(client, ravi["id"], 500)
    before = ledger_count(client)
    chat = Chat(client)
    body = chat.send("How much does Ravi earn?")
    assert "don't keep a record of what Ravi Kumar" in chat.reply and ravi["code"] in chat.reply
    assert '"How much does Ravi owe me?"' in chat.reply
    assert "₹500" not in chat.reply and "Today" not in chat.reply
    assert body.get("result") is None  # text only: the frozen frontend has no card for it
    assert chat.action is None and chat.step == "idle"
    assert ledger_count(client) == before


def test_known_customer_reply_in_hindi_and_telugu(client: TestClient) -> None:
    register(client, "Ravi", "Kumar")
    for language, word in (("hi", "कमाई"), ("te", "సంపాదన")):
        chat = Chat(client)
        chat.send("How much does Ravi earn?", language=language)
        assert word in chat.reply and "Ravi Kumar" in chat.reply, chat.reply


# --- "How much did Ramesh sell?" (same report) --------------------------------------------------


def test_named_sell_questions_are_about_the_person() -> None:
    for text, kind, names in (
        ("How much did Ramesh sell?", "sold_by", ["Ramesh"]),
        ("How much did Ramesh sell today?", "sold_by", ["Ramesh"]),
        ("What did Ramesh sell?", "sold_by", ["Ramesh"]),
        ("How much did I sell to Ramesh?", "history", ["Ramesh"]),
        ("How much did we sell to Ravi Kumar today?", "history", ["Ravi", "Kumar"]),
    ):
        request = understand(text).request
        assert (request.kind, request.names) == (kind, names), text


def test_unnamed_sell_questions_are_unchanged() -> None:
    for text in ("How much did I sell today?", "How much did my shop sell today?", "What did I sell today?",
                 "How many items did I sell today?", "Ivala sales entha?"):
        assert understand(text).request.kind == "summary", text
    for text in ("How much did I sell this week?", "What were sales this week?", "How much did my shop sell this week?"):
        request = understand(text).request
        assert (request.kind, request.topic) == ("brain", "sales"), text
    assert understand("Which product sold the most?").request.topic == "best_sellers"
    assert understand("Ramesh bought goods for 500, paid 200 cash").request is None  # an entry, not a question


def test_named_seller_unknown_gets_not_found_never_the_summary(client: TestClient) -> None:
    chat = Chat(client)
    body = chat.send("How much did Ramesh sell?")
    assert "couldn't find a customer named Ramesh" in chat.reply
    assert "Today" not in chat.reply and body.get("result") is None


def test_named_seller_known_gets_what_can_be_asked_instead(client: TestClient) -> None:
    ravi = register(client, "Ravi", "Kumar")
    credit_sale(client, ravi["id"], 500)
    before = ledger_count(client)
    chat = Chat(client)
    body = chat.send("How much did Ravi sell?")
    assert "not what Ravi Kumar" in chat.reply and ravi["code"] in chat.reply
    assert "₹500" not in chat.reply and "Today" not in chat.reply
    assert body.get("result") is None and chat.action is None and chat.step == "idle"
    assert ledger_count(client) == before


def test_sold_to_a_customer_shows_their_entries(client: TestClient) -> None:
    ravi = register(client, "Ravi", "Kumar")
    credit_sale(client, ravi["id"], 500)
    chat = Chat(client)
    body = chat.send("How much did I sell to Ravi?")
    assert body["result"]["type"] == "history"
    assert body["result"]["customer"]["id"] == ravi["id"]
    assert "₹500" in chat.reply


def test_named_seller_reply_in_hindi_and_telugu(client: TestClient) -> None:
    register(client, "Ravi", "Kumar")
    for language, word in (("hi", "बिक्री"), ("te", "అమ్మకాలు")):
        chat = Chat(client)
        chat.send("How much did Ravi sell?", language=language)
        assert word in chat.reply and "Ravi Kumar" in chat.reply, chat.reply
