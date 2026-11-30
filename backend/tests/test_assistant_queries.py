"""Milestone 2C: read-only questions in English, Hindi and Telugu, and identification by
mobile number. Every answer comes from the ledger or the daily report, and asking never
creates or changes a business record."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.assistant.locales import en, hi, te
from tests.api import post_reversal, repay, sale
from tests.assistant_helpers import Chat, business_snapshot, credit_sale, ledger_count, register_with_aliases


@pytest.fixture
def ravi(client: TestClient) -> dict[str, Any]:
    """Ravi Teja with verified Telugu and Hindi spellings and an outstanding balance of ₹300."""
    customer = register_with_aliases(
        client, "Ravi", "Teja", "9876543210",
        aliases=[("first", "రవి"), ("last", "తేజ"), ("first", "रवि"), ("last", "तेजा")],
    )
    sale(client, customer_id=customer["id"], total=50_000, cash=10_000)  # udhaar ₹400
    repay(client, customer_id=customer["id"], amount=10_000)  # balance ₹300
    return customer


# --- Balance ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "language", "expected"),
    [
        ("How much does Ravi owe me?", "en", "Ravi Teja (C-0001) owes you ₹300."),
        ("What is Ravi's balance?", "en", "Ravi Teja (C-0001) owes you ₹300."),
        ("Ravi ka udhaar kitna hai?", "hi", "Ravi Teja (C-0001) पर ₹300 बकाया है।"),
        ("रवि का उधार कितना है?", "hi", "Ravi Teja (C-0001) पर ₹300 बकाया है।"),
        ("Ravi ki balance entha undi?", "te", "Ravi Teja (C-0001) మీకు ₹300 బాకీ ఉన్నారు."),
        ("రవి బాకీ ఎంత?", "te", "Ravi Teja (C-0001) మీకు ₹300 బాకీ ఉన్నారు."),
    ],
)
def test_balance_questions(
    client: TestClient, db: Session, ravi: dict, text: str, language: str, expected: str
) -> None:
    before = business_snapshot(db)
    chat = Chat(client)
    body = chat.send(text)
    assert chat.reply == expected
    assert chat.last["language"] == language
    assert body["result"] == {
        "type": "balance",
        "customer": {"id": ravi["id"], "code": "C-0001", "full_name": "Ravi Teja", "mobile": "9876543210"},
        "balance_paise": 30_000,
    }
    assert chat.step == "idle" and chat.action is None and chat.last["offer"] is None
    assert business_snapshot(db) == before  # nothing created or changed


def test_balance_matches_the_ledger_and_customer_screens(client: TestClient, ravi: dict) -> None:
    chat = Chat(client)
    body = chat.send("How much does Ravi owe me?")
    ledger = client.get(f"/api/customers/{ravi['id']}/ledger").json()
    customer = client.get(f"/api/customers/{ravi['id']}").json()
    assert body["result"]["balance_paise"] == ledger["balance_paise"] == customer["balance_paise"] == 30_000


def test_zero_balance(client: TestClient) -> None:
    register_with_aliases(client, "Ravi", "Teja")
    chat = Chat(client)
    body = chat.send("How much does Ravi owe me?")
    assert body["result"]["balance_paise"] == 0
    assert chat.reply == "Ravi Teja (C-0001) has no outstanding balance (₹0)."


def test_balance_question_without_a_name_asks_which_customer(client: TestClient, db: Session, ravi: dict) -> None:
    before = business_snapshot(db)
    chat = Chat(client)
    body = chat.send("What is the balance?")
    assert chat.reply == en.ASK_WHICH_CUSTOMER
    assert body["result"] is None
    body = chat.send("Ravi")
    assert body["result"]["balance_paise"] == 30_000
    assert chat.step == "idle"
    assert business_snapshot(db) == before


def test_unknown_customer_is_never_guessed(client: TestClient, db: Session, ravi: dict) -> None:
    before = business_snapshot(db)
    chat = Chat(client)
    body = chat.send("How much does Mahesh owe me?")
    assert body["result"] is None
    assert "couldn't find a customer named Mahesh" in chat.reply
    assert business_snapshot(db) == before


def test_similar_spelling_is_only_a_suggestion(client: TestClient, db: Session, ravi: dict) -> None:
    before = business_snapshot(db)
    chat = Chat(client)
    body = chat.send("How much does Ravvi owe me?")
    assert body["result"] is None  # never answered for a guessed customer
    assert chat.last["offer"]["type"] == "suggestion"
    body = chat.select("suggestion", ravi["id"])
    assert body["result"]["balance_paise"] == 30_000
    assert business_snapshot(db) == before  # the tap saved no alias


def test_same_first_name_asks_for_the_surname(client: TestClient, ravi: dict) -> None:
    other = register_with_aliases(client, "Ravi", "Kumar")
    sale(client, customer_id=other["id"], total=20_000, cash=0)
    chat = Chat(client)
    body = chat.send("How much does Ravi owe me?")
    assert body["result"] is None
    assert chat.last["offer"]["type"] == "candidate"
    assert {c["id"] for c in chat.last["offer"]["customers"]} == {ravi["id"], other["id"]}
    body = chat.send("Kumar")
    assert body["result"]["customer"]["id"] == other["id"]
    assert body["result"]["balance_paise"] == 20_000


def test_namesakes_are_told_apart_by_mobile(client: TestClient, ravi: dict) -> None:
    twin = register_with_aliases(client, "Ravi", "Teja", "9123456780")
    credit_sale(client, twin["id"], 70)
    chat = Chat(client)
    chat.send("How much does Ravi Teja owe me?")
    assert chat.last["offer"]["type"] == "candidate"
    body = chat.send("9123456780")
    assert body["result"]["customer"]["id"] == twin["id"]
    assert body["result"]["balance_paise"] == 7_000


# --- Identification by mobile number ----------------------------------------------------


def test_balance_by_mobile_number(client: TestClient, ravi: dict) -> None:
    chat = Chat(client)
    body = chat.send("What is the balance of 9876543210?")
    assert body["result"]["customer"]["id"] == ravi["id"]


def test_mobile_number_answers_who_the_customer_is(client: TestClient, ravi: dict) -> None:
    chat = Chat(client)
    chat.send("Show transaction history")
    assert chat.reply == en.ASK_WHICH_CUSTOMER
    body = chat.send("9876543210")
    assert body["result"]["type"] == "history"
    assert body["result"]["customer"]["id"] == ravi["id"]


def test_unknown_mobile_number(client: TestClient, ravi: dict) -> None:
    chat = Chat(client)
    body = chat.send("What is the balance of 9000000001?")
    assert body["result"] is None
    assert chat.reply == en.mobile_not_found("9000000001")


def test_sale_customer_by_mobile_number(client: TestClient, ravi: dict) -> None:
    chat = Chat(client)
    chat.send("Sale of 200 on credit")
    assert chat.reply == en.ASK_CUSTOMER
    chat.send("+91 98765 43210")
    assert chat.action["preview"]["customer"]["id"] == ravi["id"]
    chat.send("yes")
    assert ledger_count(client) == 3


def test_mobile_lookup_is_shop_scoped(client: TestClient, ravi: dict) -> None:
    shop = client.post("/api/shops", json={"name": "Second shop"}).json()["id"]
    chat = Chat(client, shop=shop)
    body = chat.send("What is the balance of 9876543210?")
    assert body["result"] is None
    assert "9876543210" in chat.reply
    body = chat.send("How much does Ravi owe me?")
    assert body["result"] is None  # Ravi belongs to the other shop


# --- History ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "language", "header"),
    [
        ("Show Ravi's transaction history", "en", "Transactions for Ravi Teja (C-0001). Balance now ₹300:"),
        ("Ravi ne kitna udhaar liya?", "hi", "Ravi Teja (C-0001) के लेनदेन। अभी बकाया ₹300:"),
        ("रवि का हिसाब दिखाओ", "hi", "Ravi Teja (C-0001) के लेनदेन। अभी बकाया ₹300:"),
        ("Ravi transactions chupinchu", "te", "Ravi Teja (C-0001) లావాదేవీలు. ఇప్పటి బకాయి ₹300:"),
        ("రవి లావాదేవీలు చూపించు", "te", "Ravi Teja (C-0001) లావాదేవీలు. ఇప్పటి బకాయి ₹300:"),
    ],
)
def test_history_questions(
    client: TestClient, db: Session, ravi: dict, text: str, language: str, header: str
) -> None:
    before = business_snapshot(db)
    chat = Chat(client)
    body = chat.send(text)
    assert chat.last["language"] == language
    lines = chat.reply.split("\n")
    assert lines[0] == header
    assert len(lines) == 3  # one line per transaction
    result = body["result"]
    assert result["type"] == "history"
    assert result["total_count"] == 2
    assert result["balance_paise"] == 30_000
    newest, oldest = result["transactions"]
    assert newest["kind"] == "repayment" and newest["repayment_paise"] == 10_000
    assert newest["balance_after_paise"] == 30_000
    assert oldest["kind"] == "sale" and oldest["credit_paise"] == 40_000 and oldest["cash_paise"] == 10_000
    assert oldest["balance_after_paise"] == 40_000
    assert business_snapshot(db) == before


def test_history_lines_show_the_backend_amounts(client: TestClient, ravi: dict) -> None:
    chat = Chat(client)
    chat.send("Show Ravi's history")
    assert chat.reply.split("\n")[1:] == [
        "28/11/2026: Payment ₹100 (cash) → balance ₹300",  # the method is shown (2U)
        "28/11/2026: Sale ₹500 (cash ₹100, udhaar ₹400) → balance ₹400",
    ]


def test_history_matches_the_ledger_screen(client: TestClient, ravi: dict) -> None:
    chat = Chat(client)
    body = chat.send("Show Ravi's history")
    ledger = client.get(f"/api/customers/{ravi['id']}/ledger").json()
    assert [t["id"] for t in body["result"]["transactions"]] == [e["id"] for e in ledger["entries"]]
    assert [t["balance_after_paise"] for t in body["result"]["transactions"]] == [
        e["balance_after_paise"] for e in ledger["entries"]
    ]


def test_history_shows_reversals(client: TestClient, ravi: dict) -> None:
    extra = sale(client, customer_id=ravi["id"], total=5_000, cash=0)
    post_reversal(client, extra["transaction"]["id"])
    chat = Chat(client)
    body = chat.send("Show Ravi's history")
    items = body["result"]["transactions"]
    assert items[0]["kind"] == "reversal" and items[0]["reverses_id"] == extra["transaction"]["id"]
    assert items[1]["reversed_by_id"] == items[0]["id"]
    assert body["result"]["balance_paise"] == 30_000
    assert f"Reversal #{extra['transaction']['id']} (−₹50)" in chat.reply


def test_empty_history(client: TestClient) -> None:
    register_with_aliases(client, "Ravi", "Teja")
    chat = Chat(client)
    body = chat.send("Show Ravi's history")
    assert body["result"]["transactions"] == [] and body["result"]["total_count"] == 0
    assert chat.reply == "Ravi Teja (C-0001) has no transactions yet. Balance ₹0."


def test_long_history_is_limited(client: TestClient, ravi: dict) -> None:
    for _ in range(12):
        sale(client, customer_id=ravi["id"], total=1_000, cash=1_000)
    chat = Chat(client)
    body = chat.send("Show Ravi's history")
    assert body["result"]["total_count"] == 14
    assert len(body["result"]["transactions"]) == 10
    lines = chat.reply.split("\n")
    assert "(latest 10 of 14)" in lines[0]
    assert len(lines) == 6  # header + the newest five in the message


# --- Today's summary --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "language", "first_line"),
    [
        ("How much did I sell today?", "en", "Today (28/11/2026):"),
        ("Today's summary", "en", "Today (28/11/2026):"),
        # Manual test (2026-11-30): "Daily" and "Give" were read as a customer's name.
        ("Show me today's daily summary.", "en", "Today (28/11/2026):"),
        ("Give me today's summary", "en", "Today (28/11/2026):"),
        ("How much did I sell today? Give me a summary of today's sales, cash, UPI, credit and collections.",
         "en", "Today (28/11/2026):"),
        ("Aaj kitni collection hui?", "hi", "आज (28/11/2026):"),
        ("आज कितनी बिक्री हुई?", "hi", "आज (28/11/2026):"),
        ("Ivala sales entha?", "te", "ఈరోజు (28/11/2026):"),
        ("ఈరోజు అమ్మకాలు ఎంత?", "te", "ఈరోజు (28/11/2026):"),
    ],
)
def test_summary_questions(
    client: TestClient, db: Session, ravi: dict, text: str, language: str, first_line: str
) -> None:
    sale(client, total=12_000, cash=12_000)  # walk-in
    before = business_snapshot(db)
    chat = Chat(client)
    body = chat.send(text)
    assert chat.last["language"] == language
    assert chat.reply.split("\n")[0] == first_line
    report = client.get("/api/reports/daily", params={"date": "2026-11-28"}).json()
    result = body["result"]
    assert result["type"] == "summary"
    assert result["date"] == "2026-11-28"
    assert result["sales_paise"] == report["net_sales_paise"] == 62_000
    assert result["cash_sales_paise"] == report["net_cash_sales_paise"] == 22_000
    assert result["credit_given_paise"] == report["net_credit_given_paise"] == 40_000
    assert result["repayments_paise"] == report["net_repayments_paise"] == 10_000
    assert result["cash_collected_paise"] == report["cash_collected_paise"] == 32_000
    assert result["current_outstanding_paise"] == 30_000
    assert business_snapshot(db) == before


def test_summary_says_cash_collected_not_cash_in_hand(client: TestClient, ravi: dict) -> None:
    for text in ("How much did I sell today?", "Aaj kitni collection hui?", "Ivala sales entha?"):
        chat = Chat(client)
        chat.send(text)
        assert "in hand" not in chat.reply.lower()
    chat = Chat(client)
    chat.send("How much did I sell today?")
    assert "Cash collected ₹200" in chat.reply  # ₹100 cash sale + ₹100 payment


def test_summary_subtracts_reversals(client: TestClient, ravi: dict) -> None:
    extra = sale(client, total=5_000, cash=5_000)
    post_reversal(client, extra["transaction"]["id"])
    chat = Chat(client)
    body = chat.send("How much did I sell today?")
    assert body["result"]["sales_paise"] == 50_000
    assert body["result"]["reversal_count"] == 1
    assert "already subtracted" in chat.reply


def test_summary_uses_the_business_day(client: TestClient, clock: Any, ravi: dict) -> None:
    clock.set("2026-11-28T20:00:00Z")  # 29 Nov 01:30 in India: a new business day
    chat = Chat(client)
    body = chat.send("How much did I sell today?")
    assert body["result"]["date"] == "2026-11-29"
    assert body["result"]["sales_paise"] == 0
    assert body["result"]["current_outstanding_paise"] == 30_000


def test_summary_is_shop_scoped(client: TestClient, ravi: dict) -> None:
    shop = client.post("/api/shops", json={"name": "Second shop"}).json()["id"]
    chat = Chat(client, shop=shop)
    body = chat.send("How much did I sell today?")
    assert body["result"]["sales_paise"] == 0 and body["result"]["current_outstanding_paise"] == 0


# --- Questions during a sale -------------------------------------------------------------


def test_question_while_a_sale_waits_for_confirmation(client: TestClient, db: Session, ravi: dict) -> None:
    chat = Chat(client)
    chat.send("Ravi took goods worth 200 on credit")
    action_id = chat.action_id
    before = business_snapshot(db)
    body = chat.send("How much does Ravi owe me?")
    assert body["result"]["balance_paise"] == 30_000  # the unconfirmed sale is not counted
    assert chat.action_id == action_id and chat.step == "awaiting_confirmation"
    assert en.CONFIRM_REASK in chat.reply
    assert business_snapshot(db) == before
    chat.send("yes")
    assert client.get(f"/api/customers/{ravi['id']}").json()["balance_paise"] == 50_000


def test_summary_while_a_question_is_pending(client: TestClient, ravi: dict) -> None:
    chat = Chat(client)
    chat.send("Ravi 500 200")
    assert chat.reply == en.ASK_TOTAL_UNCLEAR
    body = chat.send("How much did I sell today?")
    assert body["result"]["type"] == "summary"
    assert chat.step == "collecting"
    assert en.ASK_TOTAL in chat.reply  # the sale's question is asked again
    chat.send("500")
    chat.send("200")
    chat.send("cash")
    assert chat.action["preview"]["credit_paise"] == 30_000


def test_ambiguous_question_during_a_sale_is_not_guessed(client: TestClient, ravi: dict) -> None:
    register_with_aliases(client, "Ravi", "Kumar")
    chat = Chat(client)
    chat.send("Ravi Teja took goods worth 200 on credit")
    body = chat.send("How much does Ravi owe me?")
    assert body["result"] is None
    assert en.QUERY_BUSY in chat.reply
    assert chat.step == "awaiting_confirmation"


def test_amount_with_question_words_is_still_a_sale(client: TestClient, ravi: dict) -> None:
    chat = Chat(client)
    body = chat.send("How much? Ravi took goods worth 500 on credit, balance pending")
    assert body["result"] is None
    assert chat.action["preview"]["credit_paise"] == 50_000


def test_query_replies_follow_the_language_override(client: TestClient, ravi: dict) -> None:
    chat = Chat(client)
    chat.send("How much does Ravi owe me?", language="te")
    assert chat.reply == te.balance_reply(lambda p: f"₹{p // 100}", "Ravi Teja", "C-0001", 30_000)
    chat.send("How much does Ravi owe me?", language="hi")
    assert chat.reply == hi.balance_reply(lambda p: f"₹{p // 100}", "Ravi Teja", "C-0001", 30_000)


def test_conversation_stored_before_2c_keeps_working(client: TestClient, db: Session, ravi: dict, clock: Any) -> None:
    """A 2B state has no proposal / resume / last_customer_id keys; they get defaults."""
    from app.modules.assistant import service as assistant

    chat = Chat(client)
    old_state = {"step": "idle", "task": None, "offer": None, "pending_action_id": None}
    assistant.write_state(db, chat.id, expected_version=0, state=old_state, now=clock())
    db.commit()
    body = chat.send("How much does Ravi owe me?")
    assert body["result"]["balance_paise"] == 30_000
    chat.send("we call him Teju")  # "him" = the customer just asked about
    assert chat.last["proposal"]["customer"]["id"] == ravi["id"]
