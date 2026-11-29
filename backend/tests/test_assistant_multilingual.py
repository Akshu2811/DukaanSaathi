"""Telugu and Hindi sale conversations end to end through the API (milestone 2B)."""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.modules.assistant.locales import hi, te
from tests.api import balance
from tests.assistant_helpers import Chat, ledger_count, register_with_aliases


@pytest.fixture
def ramesh(client: TestClient) -> dict[str, Any]:
    """Ramesh Kumar with verified Telugu and Hindi spellings."""
    return register_with_aliases(
        client,
        "Ramesh",
        "Kumar",
        aliases=[("first", "రమేష్"), ("last", "కుమార్"), ("first", "रमेश"), ("last", "कुमार")],
    )


def preview(chat: Chat) -> tuple[int, int, int]:
    p = chat.action["preview"]
    return p["total_paise"] // 100, p["cash_paise"] // 100, p["credit_paise"] // 100


# --- Telugu ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "method_reply", "expected"),
    [
        ("రమేష్ 500 రూపాయల సరుకులు తీసుకున్నాడు, 200 నగదు ఇచ్చాడు", None, (500, 200, 300)),  # partial
        ("రమేష్‌కి 500 సరుకులు ఇచ్చాను, మొత్తం అప్పు", None, (500, 0, 500)),  # full credit
        # "paid in full" without cash or UPI: asked (2U)
        ("రమేష్ ఐదొందలు సరుకులు తీసుకున్నాడు, పూర్తిగా ఇచ్చాడు", "నగదు", (500, 500, 0)),
        ("Ramesh ki 500 sarukulu ichanu, motham appu", None, (500, 0, 500)),  # romanized Telugu
    ],
)
def test_telugu_sales(
    client: TestClient, ramesh: dict, text: str, method_reply: str | None, expected: tuple[int, int, int]
) -> None:
    chat = Chat(client)
    chat.send(text)
    assert chat.last["language"] == "te"
    if method_reply is not None:
        assert chat.reply == te.ask_method(lambda p: f"₹{p // 100}", expected[1] * 100)
        chat.send(method_reply)
        assert chat.last["language"] == "te"
    assert preview(chat) == expected
    assert chat.action["preview"]["customer"]["id"] == ramesh["id"]
    assert te.CHECK_SALE in chat.reply
    assert ledger_count(client) == 0  # nothing saved before confirmation
    body = chat.send("అవును")
    assert body["transaction"]["total_paise"] == expected[0] * 100
    assert "సేవ్ అయింది" in chat.reply
    assert ledger_count(client) == 1
    assert balance(client, ramesh["id"]) == expected[2] * 100


def test_calculated_amounts_are_explained_in_the_reply_language(client: TestClient, ramesh: dict) -> None:
    chat = Chat(client)
    chat.send("రమేష్ 500 రూపాయల సరుకులు తీసుకున్నాడు, 200 నగదు ఇచ్చాడు")
    assert "లెక్క: మొత్తం − నగదు" in chat.reply
    assert "total − cash" not in chat.reply
    chat.send("cancel")
    chat.send("रमेश ने 500 का सामान लिया, 200 नकद दिए")
    assert "गणना: कुल − नकद" in chat.reply


def test_telugu_walk_in_sale(client: TestClient) -> None:
    chat = Chat(client)
    chat.send("నగదు అమ్మకం 120")
    assert preview(chat) == (120, 120, 0)
    assert chat.action["preview"]["customer"] is None
    chat.send("సరే")
    assert ledger_count(client) == 1


def test_telugu_ambiguous_amounts_are_asked_in_telugu(client: TestClient, ramesh: dict) -> None:
    chat = Chat(client)
    chat.send("రమేష్ 500 200")
    assert chat.reply == te.ASK_TOTAL_UNCLEAR
    chat.send("500")
    assert chat.reply == te.ASK_PAID  # the short answer keeps the conversation in Telugu
    chat.send("200")
    assert chat.reply == te.ask_method(lambda p: f"₹{p // 100}", 20_000)
    chat.send("నగదు")
    assert preview(chat) == (500, 200, 300)
    assert chat.action["evidence"]["total"]["source"] == "answer"


def test_telugu_cancel(client: TestClient, ramesh: dict) -> None:
    chat = Chat(client)
    chat.send("రమేష్‌కి 500 సరుకులు ఇచ్చాను, మొత్తం అప్పు")
    chat.send("వద్దు")
    assert chat.reply == te.CANCELLED
    assert ledger_count(client) == 0


def test_telugu_upi_is_recorded_as_upi(client: TestClient, ramesh: dict) -> None:
    chat = Chat(client)
    chat.send("రమేష్ 500 సరుకులు తీసుకున్నాడు, 200 ఫోన్ పే లో ఇచ్చాడు")
    assert preview(chat) == (500, 0, 300)  # (total, cash, credit): the 200 is UPI, never cash
    assert chat.action["preview"]["upi_paise"] == 20_000
    assert te.UPI_NOTE in chat.reply
    chat.send("అవును")
    assert ledger_count(client) == 1


def test_telugu_name_without_alias_offers_a_suggestion_only(client: TestClient) -> None:
    suresh = register_with_aliases(client, "Suresh", "Reddy")  # no Telugu spelling saved
    chat = Chat(client)
    chat.send("సురేష్ 300 సరుకులు తీసుకున్నాడు, మొత్తం అప్పు")
    assert chat.action is None  # never auto-selected
    assert chat.last["offer"]["type"] == "suggestion"
    assert [c["id"] for c in chat.last["offer"]["customers"]] == [suresh["id"]]
    chat.select("suggestion", suresh["id"])
    assert chat.action["preview"]["customer"]["id"] == suresh["id"]
    # The tap does not save the Telugu spelling as an alias.
    assert client.get(f"/api/customers/{suresh['id']}").json()["aliases"] == []


def test_telugu_namesake_needs_verification(client: TestClient, ramesh: dict) -> None:
    second = register_with_aliases(
        client, "Ramesh", "Kumar", "9876543210", aliases=[("first", "రమేష్"), ("last", "కుమార్")]
    )
    chat = Chat(client)
    chat.send("రమేష్ కుమార్ 500 సరుకులు తీసుకున్నాడు, మొత్తం అప్పు")
    assert chat.action is None
    assert chat.last["offer"]["type"] == "candidate"
    chat.select("candidate", second["id"])
    assert chat.step == "verifying"
    assert chat.action is None
    assert "C-0002" in chat.reply and "9876543210" in chat.reply
    chat.select("verify_namesake", second["id"])
    assert chat.action["preview"]["customer"]["id"] == second["id"]
    chat.send("అవును")
    assert balance(client, second["id"]) == 50_000
    assert balance(client, ramesh["id"]) == 0


# --- Hindi ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "method_reply", "expected"),
    [
        ("रमेश ने 500 का सामान लिया, 200 नकद दिए", None, (500, 200, 300)),  # partial
        ("रमेश को 500 का सामान दिया, पूरा उधार", None, (500, 0, 500)),  # full credit
        # "paid in full" without cash or UPI: asked (2U)
        ("रमेश ने डेढ़ सौ का सामान लिया, पूरे पैसे दिए", "नकद", (150, 150, 0)),
        ("रमेश ने साढ़े तीन सौ का सामान लिया, सवा सौ नकद दिए", None, (350, 125, 225)),
        ("Ramesh ko 500 ka saman diya, 200 nakad diye", None, (500, 200, 300)),  # romanized Hindi
        ("Ramesh ne paanch sau ka saman liya, poore paise diye", "nakad", (500, 500, 0)),
    ],
)
def test_hindi_sales(
    client: TestClient, ramesh: dict, text: str, method_reply: str | None, expected: tuple[int, int, int]
) -> None:
    chat = Chat(client)
    chat.send(text)
    assert chat.last["language"] == "hi"
    if method_reply is not None:
        assert chat.reply == hi.ask_method(lambda p: f"₹{p // 100}", expected[1] * 100)
        chat.send(method_reply)
        assert chat.last["language"] == "hi"
    assert preview(chat) == expected
    assert hi.CHECK_SALE in chat.reply
    assert ledger_count(client) == 0
    chat.send("हाँ")
    assert "सेव हो गया" in chat.reply
    assert ledger_count(client) == 1
    assert balance(client, ramesh["id"]) == expected[2] * 100


def test_hindi_walk_in_sale(client: TestClient) -> None:
    chat = Chat(client)
    chat.send("नकद बिक्री 120")
    assert preview(chat) == (120, 120, 0)
    chat.send("ठीक है")
    assert ledger_count(client) == 1


def test_hindi_ambiguous_amounts_are_asked_in_hindi(client: TestClient, ramesh: dict) -> None:
    chat = Chat(client)
    chat.send("रमेश 500 200")
    assert chat.reply == hi.ASK_TOTAL_UNCLEAR
    chat.send("500")
    assert chat.reply == hi.ASK_PAID
    chat.send("200")
    assert chat.reply == hi.ask_method(lambda p: f"₹{p // 100}", 20_000)
    chat.send("UPI")
    assert preview(chat) == (500, 0, 300)
    assert chat.action["preview"]["upi_paise"] == 20_000


def test_hindi_answer_that_leaves_an_amount_unexplained_is_refused(client: TestClient, ramesh: dict) -> None:
    chat = Chat(client)
    chat.send("रमेश 500 200")
    chat.send("500")
    chat.send("कुछ नहीं")  # cash 0: then what was the 200? Never silently ignored.
    assert chat.action is None
    assert "₹200" in chat.reply and "किसलिए" in chat.reply


def test_hindi_upi_is_recorded_as_upi_and_no_cancels(client: TestClient, ramesh: dict) -> None:
    chat = Chat(client)
    chat.send("रमेश ने 500 का सामान लिया, 200 फोनपे से दिए")
    assert chat.action["preview"]["upi_paise"] == 20_000
    assert chat.action["preview"]["cash_paise"] == 0
    assert hi.UPI_NOTE in chat.reply
    chat.send("नहीं")
    assert chat.reply == hi.CANCELLED
    assert ledger_count(client) == 0


def test_hindi_name_without_alias_offers_a_suggestion(client: TestClient) -> None:
    suresh = register_with_aliases(client, "Suresh", "Reddy")
    chat = Chat(client)
    chat.send("सुरेश ने 300 का सामान लिया, पूरा उधार")
    assert chat.last["offer"]["type"] == "suggestion"
    assert chat.action is None
    chat.select("suggestion", suresh["id"])
    assert preview(chat) == (300, 0, 300)


def test_hindi_impossible_sale_is_explained_in_hindi(client: TestClient, ramesh: dict) -> None:
    chat = Chat(client)
    chat.send("रमेश ने 500 का सामान लिया, 600 नकद दिए")
    assert "से ज़्यादा नहीं हो सकता" in chat.reply
    assert chat.action is None


# --- Language behaviour ---------------------------------------------------------------------


def test_manual_language_overrides_replies(client: TestClient, ramesh: dict) -> None:
    chat = Chat(client)
    chat.send("Ramesh took goods worth 500 on credit", language="te")
    assert chat.last["language"] == "te"
    assert te.CHECK_SALE in chat.reply
    chat.send("yes", language="te")
    assert "సేవ్ అయింది" in chat.reply


def test_language_switches_on_a_clear_new_message(client: TestClient, ramesh: dict) -> None:
    chat = Chat(client)
    chat.send("రమేష్ 500 200")
    assert chat.last["language"] == "te"
    chat.send("cancel")
    assert chat.last["language"] == "te"  # a one-word reply keeps the language
    chat.send("Ramesh bought goods for 500, paid 200 cash")
    assert chat.last["language"] == "en"
    assert "Please check this sale" in chat.reply


def test_english_conversation_stays_english(client: TestClient, ramesh: dict) -> None:
    chat = Chat(client)
    chat.send("Ramesh bought goods for 500, paid 200 cash")
    assert chat.last["language"] == "en"
    chat.send("yes")
    assert "Saved. Ramesh Kumar's balance is now ₹300." in chat.reply
