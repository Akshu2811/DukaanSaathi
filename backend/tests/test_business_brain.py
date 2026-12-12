"""Day 2, Phase 3: Business Brain (read-only business insights, API and chat).

The test clock defaults to Saturday 2026-11-28 11:30 IST (06:00 UTC), so "today" is 28 Nov and
"this week" is Monday 23 Nov to today. Every figure comes from an existing report or ledger
service; nothing is written.
"""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.assistant.nlu.requests import QueryRequest, understand
from tests.api import (
    balance,
    create_product,
    error_code,
    expense,
    headers,
    new_key,
    new_shop,
    opening_stock,
    post_reversal,
    purchase,
    register,
    repay,
    sale,
)
from tests.assistant_helpers import Chat, business_snapshot
from tests.conftest import FakeClock

SUMMARY = "/api/business-brain/summary"
BEST = "/api/business-brain/best-sellers"
TODAY = "2026-11-28T06:00:00"


def summary(client: TestClient, *, shop: int | None = None, **params: str) -> dict[str, Any]:
    response = client.get(SUMMARY, params=params, headers=headers(shop))
    assert response.status_code == 200, response.text
    return response.json()


def sell_lines(client: TestClient, lines: list[tuple[dict, int, int]], *, cash: bool = True) -> int:
    """A confirmed walk-in sale with product lines [(product, quantity_milli, line_total_paise)]."""
    total = sum(t for _, _, t in lines)
    body = {
        "total_paise": total,
        "cash_paise": total if cash else 0,
        "upi_paise": 0 if cash else total,
        "lines": [{"product_id": p["id"], "quantity_milli": q, "line_total_paise": t} for p, q, t in lines],
        "confirmed": True,
        "idempotency_key": new_key(),
    }
    response = client.post("/api/ledger/sales", json=body)
    assert response.status_code == 201, response.text
    return response.json()["transaction"]["id"]


def stocked(client: TestClient, name: str, unit: str = "packet", qty: int = 100_000) -> dict[str, Any]:
    product = create_product(client, name, unit)
    opening_stock(client, product["id"], qty)
    return product


# --- Periods -----------------------------------------------------------------------------------

def test_an_empty_day_is_all_zero_and_says_why(client: TestClient) -> None:
    body = summary(client)
    assert body["period"] == {"kind": "day", "from": "2026-11-28", "to": "2026-11-28", "days": 1,
                              "timezone": "Asia/Kolkata"}
    assert body["sales"]["net_sales_paise"] == 0 and body["sales"]["sale_count"] == 0
    assert body["money"]["total_expenses_paise"] == 0
    assert body["best_sellers"]["items"] == []
    assert body["outstanding"]["total_paise"] == 0 and body["outstanding"]["top"] == []
    assert body["profit"]["available"] is False and body["profit"]["profit_paise"] is None
    assert {r["code"] for r in body["profit"]["reasons"]} == {"no_costing_method", "no_sales"}


def test_this_week_runs_from_monday_to_today(client: TestClient) -> None:
    body = summary(client, period="week")
    assert body["period"]["from"] == "2026-11-23" and body["period"]["to"] == "2026-11-28"
    assert body["period"]["days"] == 6
    assert [d["date"] for d in body["sales"]["per_day"]] == [f"2026-11-{d}" for d in range(23, 29)]


def test_a_past_week_is_monday_to_sunday(client: TestClient) -> None:
    body = summary(client, period="week", date="2026-11-18")  # a Wednesday
    assert (body["period"]["from"], body["period"]["to"], body["period"]["days"]) == ("2026-11-16", "2026-11-22", 7)


@pytest.mark.parametrize(("params", "code"), [
    ({"date": "2026-11-29"}, "BRAIN_DATE_IN_FUTURE"),
    ({"period": "month"}, None),
])
def test_bad_periods_are_refused(client: TestClient, params: dict, code: str | None) -> None:
    response = client.get(SUMMARY, params=params)
    assert response.status_code == 422
    if code:
        assert error_code(response) == code


def test_week_boundaries_follow_business_dates(client: TestClient, clock: FakeClock) -> None:
    clock.set("2026-11-22T18:29:00")  # Sunday 22 Nov 23:59 IST: last week
    sale(client, total=10_000, cash=10_000)
    clock.set("2026-11-22T18:31:00")  # Monday 23 Nov 00:01 IST: this week
    sale(client, total=2_500, cash=2_500)
    clock.set(TODAY)
    week = summary(client, period="week")
    assert week["sales"]["net_sales_paise"] == 2_500 and week["sales"]["sale_count"] == 1
    last = summary(client, period="week", date="2026-11-22")
    assert last["sales"]["net_sales_paise"] == 10_000


def test_day_figures_equal_the_existing_reports(client: TestClient, clock: FakeClock) -> None:
    ravi = register(client, "Ravi", "Teja")
    sale(client, total=50_000, cash=20_000, upi=10_000, customer_id=ravi["id"])  # 200 udhaar
    repay(client, customer_id=ravi["id"], amount=5_000, method="upi")
    expense(client, category="rent", amount_paise=30_000, paid_method="cash")
    body = summary(client)
    daily = client.get("/api/reports/daily").json()
    fin = client.get("/api/reports/finances").json()
    s, m = body["sales"], body["money"]
    assert (s["net_sales_paise"], s["net_cash_sales_paise"], s["net_upi_sales_paise"], s["net_credit_given_paise"]) == (
        daily["net_sales_paise"], daily["net_cash_sales_paise"], daily["net_upi_sales_paise"],
        daily["net_credit_given_paise"],
    ) == (50_000, 20_000, 10_000, 20_000)
    for key in ("cash_collected_paise", "upi_collected_paise", "total_collected_paise", "total_expenses_paise",
                "net_total_movement_paise", "total_paid_to_suppliers_paise"):
        assert m[key] == fin[key], key
    assert m["expenses_by_category"]["rent"] == 30_000
    assert body["outstanding"]["total_paise"] == daily["current_outstanding_paise"] == 15_000


def test_week_sales_add_up_the_daily_reports(client: TestClient, clock: FakeClock) -> None:
    for day, amount in (("2026-11-23", 1_000), ("2026-11-25", 2_000), ("2026-11-28", 3_000)):
        clock.set(f"{day}T06:00:00")
        sale(client, total=amount, cash=amount)
    clock.set(TODAY)
    week = summary(client, period="week")
    assert week["sales"]["net_sales_paise"] == 6_000 and week["sales"]["sale_count"] == 3
    per_day = {d["date"]: d["net_sales_paise"] for d in week["sales"]["per_day"]}
    for day, amount in per_day.items():
        assert amount == client.get("/api/reports/daily", params={"date": day}).json()["net_sales_paise"]


# --- Confirmed, pending and reversed ------------------------------------------------------------

def test_pending_previews_are_not_counted(client: TestClient) -> None:
    maggi = stocked(client, "Maggi")
    client.post("/api/ledger/sales/preview", json={"total_paise": 1_000, "cash_paise": 1_000})
    Chat(client).send("cash sale of 120")  # pending sale, never confirmed
    Chat(client).send("rent expense 8000 cash")  # pending expense, never confirmed
    Chat(client).send("Walk-in sold 2 packets of Maggi for 20 cash")
    body = summary(client, period="week")
    assert body["sales"]["sale_count"] == 0 and body["money"]["total_expenses_paise"] == 0
    assert body["best_sellers"]["items"] == []
    assert maggi["id"]


def test_reversed_sales_and_payments(client: TestClient, clock: FakeClock) -> None:
    maggi = stocked(client, "Maggi")
    ravi = register(client, "Ravi", "Teja")
    clock.set("2026-11-24T06:00:00")
    kept = sell_lines(client, [(maggi, 2_000, 2_000)])
    undone = sell_lines(client, [(maggi, 9_000, 9_000)])
    sale(client, total=10_000, cash=0, customer_id=ravi["id"])
    paid = repay(client, customer_id=ravi["id"], amount=4_000, method="cash")
    clock.set("2026-11-25T06:00:00")
    assert post_reversal(client, undone).status_code == 201
    assert post_reversal(client, paid["transaction"]["id"]).status_code == 201
    clock.set(TODAY)
    week = summary(client, period="week")
    # Sales: 20 + 90 + 100 gross, 90 reversed (the reversal counts on 25 Nov, inside the week).
    assert (week["sales"]["gross_sales_paise"], week["sales"]["reversed_sales_paise"],
            week["sales"]["net_sales_paise"]) == (21_000, 9_000, 12_000)
    assert week["sales"]["reversal_count"] == 2
    # The reversed repayment collects nothing and Ravi owes the full 100 again.
    assert week["money"]["cash_collected_paise"] == 2_000
    assert week["outstanding"]["total_paise"] == balance(client, ravi["id"]) == 10_000
    # Best sellers leave out the reversed sale altogether.
    items = week["best_sellers"]["items"]
    assert [(i["name"], i["quantity_milli"], i["sales_paise"]) for i in items] == [("Maggi", 2_000, 2_000)]
    assert kept != undone


# --- Best sellers ------------------------------------------------------------------------------

def test_best_sellers_rank_by_sales_value_with_ties(client: TestClient) -> None:
    maggi, rice, soap, dal = (stocked(client, n, u) for n, u in
                              (("Maggi", "packet"), ("Rice", "kg"), ("Soap", "piece"), ("Dal", "kg")))
    sell_lines(client, [(maggi, 10_000, 15_000), (rice, 2_000, 12_000)])
    sell_lines(client, [(soap, 3_000, 15_000)], cash=False)
    sell_lines(client, [(dal, 1_000, 9_000), (rice, 1_000, 3_000)])
    sale(client, total=5_000, cash=5_000)  # no product lines
    items = summary(client)["best_sellers"]
    ranked = [(i["rank"], i["tied"], i["name"], i["sales_paise"]) for i in items["items"]]
    assert ranked == [
        (1, True, "Maggi", 15_000), (1, True, "Rice", 15_000), (1, True, "Soap", 15_000), (4, False, "Dal", 9_000),
    ]
    assert items["ranked_by"] == "sales_value"
    rice_item = next(i for i in items["items"] if i["name"] == "Rice")
    assert (rice_item["quantity_milli"], rice_item["unit"], rice_item["sale_count"]) == (3_000, "kg", 2)
    assert (items["sales_with_product_lines"], items["sales_without_product_lines"]) == (3, 1)


def test_best_sellers_endpoint_range_and_limit(client: TestClient, clock: FakeClock) -> None:
    a, b = stocked(client, "A"), stocked(client, "B")
    clock.set("2026-11-20T06:00:00")
    sell_lines(client, [(a, 1_000, 5_000)])
    clock.set("2026-11-27T06:00:00")
    sell_lines(client, [(b, 1_000, 4_000)])
    clock.set(TODAY)
    body = client.get(BEST, params={"from": "2026-11-20", "to": "2026-11-28", "limit": 1}).json()
    assert [i["name"] for i in body["items"]] == ["A"] and body["total_products"] == 2
    week = client.get(BEST, params={"from": "2026-11-23", "to": "2026-11-28"}).json()
    assert [i["name"] for i in week["items"]] == ["B"]
    bad = client.get(BEST, params={"from": "2026-11-28", "to": "2026-11-20"})
    assert bad.status_code == 422 and error_code(bad) == "REPORT_RANGE_INVALID"
    future = client.get(BEST, params={"from": "2026-11-28", "to": "2026-11-30"})
    assert future.status_code == 422 and error_code(future) == "BRAIN_DATE_IN_FUTURE"


# --- Customer outstanding ----------------------------------------------------------------------

def test_outstanding_comes_from_the_customer_ledger(client: TestClient) -> None:
    ravi, sita, gopal = register(client, "Ravi", "Teja"), register(client, "Sita", "Devi"), register(client, "Gopal", "Rao")
    sale(client, total=30_000, cash=0, customer_id=ravi["id"])
    sale(client, total=50_000, cash=0, customer_id=sita["id"])
    sale(client, total=10_000, cash=0, customer_id=gopal["id"])
    repay(client, customer_id=gopal["id"], amount=10_000, method="cash")  # settled
    out = summary(client)["outstanding"]
    assert (out["total_paise"], out["customers_with_outstanding"]) == (80_000, 2)
    assert [(c["customer"]["full_name"], c["balance_paise"]) for c in out["top"]] == [
        ("Sita Devi", 50_000), ("Ravi Teja", 30_000)
    ]
    report = client.get("/api/reports/outstanding").json()
    assert [(c["customer"]["id"], c["balance_paise"]) for c in report] == [
        (c["customer"]["id"], c["balance_paise"]) for c in out["top"]
    ]


# --- Profit ------------------------------------------------------------------------------------

def test_profit_is_never_guessed_from_purchases(client: TestClient) -> None:
    rice = create_product(client, "Rice", "kg")
    purchase(client, lines=[{"product_id": rice["id"], "quantity_milli": 10_000, "line_total_paise": 40_000}],
             paid_paise=40_000, paid_method="cash")
    sell_lines(client, [(rice, 5_000, 30_000)])
    profit = summary(client)["profit"]
    assert profit["available"] is False and profit["profit_paise"] is None
    # Every sale has lines and every unit came from a costed purchase: still no profit, because no
    # cost-of-goods method is approved. Purchases are never used as the cost of goods sold.
    assert [r["code"] for r in profit["reasons"]] == ["no_costing_method"]
    assert "purchases" in profit["basis"].lower() and "not the cost of goods sold" in profit["basis"].lower()


def test_profit_lists_what_is_missing(client: TestClient) -> None:
    maggi = stocked(client, "Maggi")  # opening stock: no recorded cost
    sell_lines(client, [(maggi, 1_000, 1_000)])
    sale(client, total=5_000, cash=5_000)  # no product lines
    reasons = {r["code"]: r for r in summary(client)["profit"]["reasons"]}
    assert set(reasons) == {"no_costing_method", "sales_without_product_lines", "stock_without_recorded_cost"}
    assert reasons["sales_without_product_lines"]["count"] == 1
    assert reasons["stock_without_recorded_cost"]["count"] == 1


# --- Security and read-only --------------------------------------------------------------------

def test_another_shop_sees_none_of_it(client: TestClient) -> None:
    ravi = register(client, "Ravi", "Teja")
    sale(client, total=30_000, cash=0, customer_id=ravi["id"])
    maggi = stocked(client, "Maggi")
    sell_lines(client, [(maggi, 1_000, 1_000)])
    other = new_shop(client)
    body = summary(client, shop=other, period="week")
    assert body["sales"]["net_sales_paise"] == 0 and body["outstanding"]["total_paise"] == 0
    assert body["best_sellers"]["items"] == [] and "Ravi" not in str(body) and "Maggi" not in str(body)
    best = client.get(BEST, params={"from": "2026-11-23", "to": "2026-11-28"}, headers=headers(other)).json()
    assert best["items"] == []
    spoof = client.get(SUMMARY, headers={"X-Shop-Id": str(other)})
    assert spoof.status_code == 403 and error_code(spoof) == "SHOP_ACCESS_DENIED"


def test_signed_out_requests_are_refused(anonymous_client: TestClient) -> None:
    for path in (SUMMARY, BEST):
        response = anonymous_client.get(path)
        assert response.status_code == 401 and error_code(response) == "NOT_AUTHENTICATED"


def test_nothing_is_ever_written(client: TestClient, db: Session) -> None:
    ravi = register(client, "Ravi", "Teja")
    sale(client, total=30_000, cash=0, customer_id=ravi["id"])
    maggi = stocked(client, "Maggi")
    sell_lines(client, [(maggi, 1_000, 1_000)])
    db.rollback()
    before = business_snapshot(db)
    summary(client)
    summary(client, period="week")
    client.get(BEST, params={"from": "2026-11-23", "to": "2026-11-28"})
    chat = Chat(client)
    for text in ("How much did I sell this week?", "What were my expenses this week?", "Which product sold the most?",
                 "How much do customers owe me?", "Did I make a profit this week?", "इस हफ्ते मुनाफा हुआ क्या?",
                 "ఈ వారం ఖర్చులు ఎంత?"):
        chat.send(text)
        assert chat.action is None
    assert business_snapshot(db) == before


# --- Chat: understanding (pure) ----------------------------------------------------------------

@pytest.mark.parametrize(("text", "topic", "period"), [
    ("How much did I sell this week?", "sales", "week"),
    ("What were my expenses this week?", "expenses", "week"),
    ("What were my expenses today?", "expenses", "today"),
    ("Which product sold the most?", "best_sellers", "week"),
    ("Best selling product today", "best_sellers", "today"),
    ("How much do customers owe me?", "outstanding", None),
    ("How much do all customers owe?", "outstanding", None),
    ("Did I make a profit this week?", "profit", "week"),
    ("How much money came in today?", "money", "today"),
    ("इस हफ्ते कितनी बिक्री हुई?", "sales", "week"),
    ("इस हफ्ते कितना खर्चा हुआ?", "expenses", "week"),
    ("सबसे ज्यादा कौन सा सामान बिका?", "best_sellers", "week"),
    ("ग्राहकों का कुल कितना उधार है?", "outstanding", None),
    ("इस हफ्ते मुनाफा हुआ क्या?", "profit", "week"),
    ("ఈ వారం ఎంత అమ్మకం జరిగింది?", "sales", "week"),
    ("ఈ వారం ఖర్చులు ఎంత?", "expenses", "week"),
    ("ఏ సరుకు ఎక్కువగా అమ్ముడైంది?", "best_sellers", "week"),
    ("కస్టమర్లు మొత్తం ఎంత బాకీ ఉన్నారు?", "outstanding", None),
    ("ఈ వారం లాభం వచ్చిందా?", "profit", "week"),
])
def test_business_questions_are_understood(text: str, topic: str, period: str | None) -> None:
    p = understand(text)
    assert p.intent == "query" and isinstance(p.request, QueryRequest), (text, p.intent, p.request)
    assert (p.request.kind, p.request.topic, p.request.period) == ("brain", topic, period), text
    assert p.money == []


@pytest.mark.parametrize("text", [
    "How much did my shop sell today?", "How much did I sell today?", "आज कितनी बिक्री हुई?",
    "ఈ రోజు ఎంత అమ్మకం జరిగింది?",
])
def test_todays_sales_use_the_existing_daily_summary(text: str) -> None:
    p = understand(text)
    assert p.intent == "query" and p.request.kind == "summary", (text, p.request)


@pytest.mark.parametrize(("text", "kind", "intent"), [
    ("How much does Ravi owe me?", "balance", "query"),  # one customer: the Round 2 balance question
    ("Ravi ka udhaar kitna hai?", "balance", "query"),
    ("Ramesh 500 udhaar", None, "sale"),
    ("rent expense 8000 cash", None, "expense"),
    ("I spent 200 on transport", None, "expense"),
    ("customers", None, "unknown"),
    ("owe", None, "query"),
    ("Show today's summary", "summary", "query"),
    ("How many Maggi packets are left?", "stock", "query"),
])
def test_round2_and_round3_messages_keep_their_meaning(text: str, kind: str | None, intent: str) -> None:
    p = understand(text)
    assert p.intent == intent, (text, p.intent)
    assert (p.request.kind if isinstance(p.request, QueryRequest) else None) == kind, (text, p.request)


def test_a_business_question_with_an_amount_is_not_a_question() -> None:
    assert understand("profit 500").request is None or understand("profit 500").request.kind != "brain"
    assert understand("expenses this week 200").intent != "query"


# --- Chat: answers -----------------------------------------------------------------------------

def _result(body: dict[str, Any]) -> None:
    # The answer is the reply text only: the frozen frontend's result card draws an unknown result
    # type as the daily summary and throws, so a Business Brain turn sends no `result`.
    assert body["result"] is None, body


def test_chat_week_sales(client: TestClient, clock: FakeClock) -> None:
    clock.set("2026-11-24T06:00:00")
    sale(client, total=12_000, cash=12_000)
    clock.set(TODAY)
    chat = Chat(client)
    _result(chat.send("How much did I sell this week?"))
    assert "₹120" in chat.reply and "23/11/2026" in chat.reply and "28/11/2026" in chat.reply


def test_chat_todays_sales_is_the_round2_summary(client: TestClient) -> None:
    sale(client, total=12_000, cash=12_000)
    chat = Chat(client)
    body = chat.send("How much did my shop sell today?")
    assert body["result"]["type"] == "summary" and body["result"]["sales_paise"] == 12_000


def test_chat_expenses_never_start_an_expense(client: TestClient) -> None:
    expense(client, category="rent", amount_paise=80_000, paid_method="cash")
    expense(client, category="transport", amount_paise=5_000, paid_method="upi")
    chat = Chat(client)
    _result(chat.send("What were my expenses this week?"))
    assert chat.last.get("pending_expense") is None and chat.action is None
    assert "₹850" in chat.reply and "₹800" in chat.reply  # total and the rent category


def test_chat_best_seller_and_tie(client: TestClient) -> None:
    maggi, soap = stocked(client, "Maggi"), stocked(client, "Soap", "piece")
    chat = Chat(client)
    chat.send("Which product sold the most?")
    assert "no confirmed sales" in chat.reply.lower()
    sell_lines(client, [(maggi, 2_000, 4_000), (soap, 1_000, 4_000)])
    _result(chat.send("Which product sold the most?"))
    assert "Maggi" in chat.reply and "Soap" in chat.reply and "tie" in chat.reply.lower()


def test_chat_customers_owe(client: TestClient) -> None:
    chat = Chat(client)
    chat.send("How much do customers owe me?")
    assert "no customer owes" in chat.reply.lower()
    ravi = register(client, "Ravi", "Teja")
    sale(client, total=30_000, cash=0, customer_id=ravi["id"])
    _result(chat.send("How much do customers owe me?"))
    assert "₹300" in chat.reply and "Ravi Teja" in chat.reply


def test_chat_profit_says_what_is_missing(client: TestClient) -> None:
    maggi = stocked(client, "Maggi")
    sell_lines(client, [(maggi, 1_000, 1_000)])
    chat = Chat(client)
    _result(chat.send("Did I make a profit this week?"))
    reply = chat.reply.lower()
    assert "can't calculate" in reply and "cost of the goods" in reply and "₹" not in chat.reply


@pytest.mark.parametrize(("text", "words"), [
    ("इस हफ्ते मुनाफा हुआ क्या?", ["मुनाफ़ा"]),
    ("इस हफ्ते कितनी बिक्री हुई?", ["बिक्री", "₹120"]),
    ("ग्राहकों का कुल कितना उधार है?", ["₹300"]),
    ("ఈ వారం లాభం వచ్చిందా?", ["లాభం"]),
    ("ఈ వారం ఎంత అమ్మకం జరిగింది?", ["అమ్మకాలు", "₹120"]),
    ("కస్టమర్లు మొత్తం ఎంత బాకీ ఉన్నారు?", ["₹300"]),
])
def test_chat_answers_in_hindi_and_telugu(client: TestClient, text: str, words: list[str]) -> None:
    ravi = register(client, "Ravi", "Teja")
    sale(client, total=12_000, cash=12_000)
    sale(client, total=30_000, cash=0, customer_id=ravi["id"])
    chat = Chat(client)
    _result(chat.send(text))
    for word in words:
        assert word in chat.reply, (text, word, chat.reply)
    assert chat.last["language"] in ("hi", "te")


def test_unsupported_periods_are_explained(client: TestClient) -> None:
    chat = Chat(client)
    _result(chat.send("Did I make a profit last month?"))
    assert "today or this week" in chat.reply.lower()


def test_unknown_questions_get_no_business_answer(client: TestClient) -> None:
    chat = Chat(client)
    body = chat.send("What will the weather be tomorrow?")
    assert body["result"] is None or body["result"].get("type") != "business_brain"
    assert chat.action is None


def test_a_question_in_the_middle_of_a_sale_keeps_the_sale(client: TestClient) -> None:
    ravi = register(client, "Ravi", "Teja")
    chat = Chat(client)
    chat.send("Ravi Teja 500")  # asks how it was paid
    asked = chat.reply
    _result(chat.send("How much do customers owe me?"))
    assert "no customer owes" in chat.reply.lower()
    assert asked.splitlines()[-1] in chat.reply  # the sale's question is asked again
    assert ravi["id"]


def test_chat_and_api_report_the_same_figures(client: TestClient, clock: FakeClock) -> None:
    clock.set("2026-11-24T06:00:00")
    ravi = register(client, "Ravi", "Teja")
    sale(client, total=12_000, cash=12_000)
    sale(client, total=30_000, cash=0, customer_id=ravi["id"])
    expense(client, category="rent", amount_paise=80_000, paid_method="cash")
    clock.set(TODAY)
    api = client.get("/api/business-brain/summary", params={"period": "week"}).json()
    chat = Chat(client)
    chat.send("How much did I sell this week?")
    assert formatted(api["sales"]["net_sales_paise"]) in chat.reply
    chat.send("What were my expenses this week?")
    assert formatted(api["money"]["total_expenses_paise"]) in chat.reply
    chat.send("How much do customers owe me?")
    assert formatted(api["outstanding"]["total_paise"]) in chat.reply


def formatted(paise: int) -> str:
    from app.modules.assistant.replies import rupees
    return rupees(paise)
