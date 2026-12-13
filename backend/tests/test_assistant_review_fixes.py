"""Fixes from the end-to-end review (12 Dec 2026).

1. A three-word name ("Ramesh Ramesh Seth") is tried by exact match before its last two words,
   and a refused payment names the customer it was about.
2. "How was business this week?" and "Who owes me the most?" are questions about the shop.
3. "1 sale", "1 customer": no plural for one.
"""

from fastapi.testclient import TestClient

from tests.api import register
from tests.assistant_helpers import Chat, credit_sale, ledger_count
from app.modules.assistant.nlu.requests import understand


def _two_rameshes(client: TestClient) -> tuple[dict, dict]:
    plain = register(client, "Ramesh", "Seth")
    doubled = register(client, "Ramesh", "Ramesh Seth")
    credit_sale(client, doubled["id"], 300)
    return plain, doubled


def test_three_word_name_finds_the_exact_customer(client: TestClient) -> None:
    _, doubled = _two_rameshes(client)
    chat = Chat(client)
    chat.send("Ramesh Ramesh Seth paid 100 by UPI")
    assert chat.action is not None, chat.reply
    assert chat.action["preview"]["customer"]["id"] == doubled["id"]
    assert chat.action["preview"]["amount_paise"] == 10000


def test_two_word_name_still_means_the_two_word_customer(client: TestClient) -> None:
    plain, _ = _two_rameshes(client)
    before = ledger_count(client)
    chat = Chat(client)
    chat.send("Ramesh Seth paid 100 by UPI")
    assert chat.action is None
    assert "Ramesh Seth" in chat.reply and plain["code"] in chat.reply  # the reply says who
    assert "doesn't owe anything" in chat.reply
    assert ledger_count(client) == before


def test_an_extra_word_before_a_name_changes_nothing(client: TestClient) -> None:
    plain, _ = _two_rameshes(client)
    credit_sale(client, plain["id"], 200)
    chat = Chat(client)
    chat.send("Yesterday Ramesh Seth paid 100 by cash")
    assert chat.action is not None, chat.reply
    assert chat.action["preview"]["customer"]["id"] == plain["id"]


def test_business_and_who_owes_questions_are_understood() -> None:
    for text, period in (
        ("How was business this week?", "week"),
        ("इस हफ्ते धंधा कैसा रहा?", "week"),
        ("ఈ వారం వ్యాపారం ఎలా ఉంది?", "week"),
    ):
        request = understand(text).request
        assert (request.kind, request.topic, request.period) == ("brain", "sales", period), text
    assert understand("How is business today?").request.kind == "summary"
    for text in ("Who owes me the most?", "Who owes me?"):
        request = understand(text).request
        assert (request.kind, request.topic) == ("brain", "outstanding"), text
    # One customer's balance is still the Round 2 question, and an entry is never a question.
    assert understand("How much does Ramesh owe me?").request.kind == "balance"
    assert understand("Ramesh paid 100 for the shop").request is None


def test_who_owes_the_most_answers_in_the_chat(client: TestClient) -> None:
    _two_rameshes(client)
    chat = Chat(client)
    chat.send("Who owes me the most?")
    assert "₹300" in chat.reply and "Ramesh Ramesh Seth" in chat.reply
    assert "(1 customer)" in chat.reply
    chat.send("How was business this week?")
    assert "(1 sale)" in chat.reply and "₹300" in chat.reply


def test_today_summary_says_one_sale(client: TestClient) -> None:
    _two_rameshes(client)
    chat = Chat(client)
    chat.send("How much did I sell today?")
    assert "(1 sale)" in chat.reply and "(1 customer)" in chat.reply
    assert "1 sales" not in chat.reply and "1 customers" not in chat.reply


# --- Second pass (competition review): off-script questions, language, interrupted question ----

import dataclasses  # noqa: E402
from typing import Any  # noqa: E402

from fastapi import FastAPI  # noqa: E402

from app.modules.assistant.nlu import language as lang  # noqa: E402
from app.modules.assistant.nlu import llm  # noqa: E402
from app.providers.base import ProviderUnavailableError  # noqa: E402


class QuestionLLM:
    """Answers the question-classification call with a canned label; records what it was asked."""

    def __init__(self, answer: dict[str, Any] | None = None, error: bool = False) -> None:
        self.answer, self.error, self.calls = answer or {}, error, []

    @property
    def available(self) -> bool:
        return True

    async def complete_json(self, system_prompt: str, user_message: str, json_schema: dict[str, Any]) -> dict[str, Any]:
        self.calls.append(user_message)
        if self.error:
            raise ProviderUnavailableError("down")
        return self.answer


def label(question: str, period: str = "none", name: str | None = None) -> dict[str, Any]:
    return {"question": question, "period": period, "customer_name": name}


def test_fallback_only_proposes_a_known_read_only_question() -> None:
    parsed = understand("Is anyone behind on their payments?")
    assert parsed.request is None and llm.needs_question_model(parsed)
    got = llm.improve(parsed, QuestionLLM(label("outstanding_all")))
    assert (got.fallback_request.kind, got.fallback_request.topic) == ("brain", "outstanding")
    # Unknown labels, "none", and provider errors change nothing.
    for fake in (QuestionLLM(label("none")), QuestionLLM({"question": "delete_everything", "period": "none",
                 "customer_name": None}), QuestionLLM(error=True)):
        assert llm.improve(parsed, fake).fallback_request is None
    # A customer question needs a name that is in the message.
    parsed = understand("What is the pending amount of Suresh?")
    if parsed.request is None:
        assert llm.improve(parsed, QuestionLLM(label("customer_balance", name="Mahesh"))).fallback_request is None


def test_fallback_is_never_asked_about_entries_or_short_answers() -> None:
    fake = QuestionLLM(label("sales"))
    for text in ("Ramesh paid 100 by UPI", "yes", "Seth", "the first", "cash sale of 120", "9876543210"):
        parsed = understand(text)
        assert not llm.needs_question_model(parsed), text
    assert llm.improve(understand("yes"), fake).fallback_request is None
    assert "yes" not in fake.calls


def test_off_script_question_is_answered_in_the_chat(client: TestClient, app: FastAPI) -> None:
    _two_rameshes(client)
    fake = QuestionLLM(label("outstanding_all"))
    app.state.providers = dataclasses.replace(app.state.providers, llm=fake)
    before = ledger_count(client)
    chat = Chat(client)
    chat.send("Is anyone behind on their payments?")
    assert "₹300" in chat.reply and "Ramesh Ramesh Seth" in chat.reply
    assert chat.action is None and ledger_count(client) == before  # read-only


def test_fallback_never_replaces_an_answer_in_progress(client: TestClient, app: FastAPI) -> None:
    _two_rameshes(client)
    fake = QuestionLLM(label("sales", "week"))
    app.state.providers = dataclasses.replace(app.state.providers, llm=fake)
    chat = Chat(client)
    chat.send("Ramesh Ramesh Seth paid 100")  # asks cash or UPI
    assert chat.step != "idle"
    chat.send("he gave it to me yesterday evening")  # not an answer the rules know
    assert "Sales this week" not in chat.reply


def test_plain_english_switches_the_reply_language_back() -> None:
    assert lang.detect("Which products are running low?").language == "en"
    assert lang.detect("How was business this week?").language == "en"
    assert lang.detect("Ramesh ki 500 ichanu").language == "te"
    assert lang.detect("Ramesh ko 500 ka saman diya").language == "hi"
    assert lang.detect("Suresh Reddy Kumar").language is None  # a name keeps the language


def test_a_new_entry_replaces_an_open_customer_question(client: TestClient) -> None:
    _two_rameshes(client)
    chat = Chat(client)
    chat.send("How much does Ramesh owe me?")  # two Rameshes: asks which one
    assert chat.step != "idle"
    chat.send("Paid 200 for transport")
    assert "expense" in chat.reply.lower()  # the three-way question, not "which customer?"


def test_more_off_script_questions_are_read_by_the_rules() -> None:
    def read(text: str) -> tuple[str | None, str | None]:
        request = understand(text).request
        return getattr(request, "kind", None), getattr(request, "topic", None)

    assert read("Who has not paid me yet?") == ("brain", "outstanding")
    assert read("What is selling well these days?") == ("brain", "best_sellers")
    assert read("What should I restock?") == ("low_stock", None)
    history = understand("What did Ramesh buy?")
    assert (history.intent, history.request.kind, history.request.names) == ("query", "history", ["Ramesh"])
    # Entries stay entries: no question, or an amount, is never turned into a question.
    assert understand("Ramesh bought goods for 500").intent == "sale"
    assert understand("Ramesh bought goods").request is None
    assert understand("I bought 10 kg rice for 500").intent == "purchase"
