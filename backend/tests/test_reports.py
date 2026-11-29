from typing import Any

from fastapi.testclient import TestClient

from tests.api import post_reversal, register, repay, sale
from tests.conftest import FakeClock

ZERO_REVERSALS = {
    "reversal_count": 0,
    "reversed_sales_paise": 0,
    "reversed_cash_sales_paise": 0,
    "reversed_credit_paise": 0,
    "reversed_repayments_paise": 0,
    "reversed_upi_sales_paise": 0,
    "reversed_cash_repayments_paise": 0,
    "reversed_upi_repayments_paise": 0,
}


def daily(client: TestClient, day: str | None = None) -> dict[str, Any]:
    url = "/api/reports/daily" + (f"?date={day}" if day else "")
    response = client.get(url)
    assert response.status_code == 200, response.text
    return response.json()


def test_daily_summary_categories(client: TestClient) -> None:
    a = register(client, "Ramesh", "Kumar")
    b = register(client, "Lakshmi", "Devi")
    sale(client, total=10_000, cash=10_000)  # walk-in cash
    sale(client, customer_id=a["id"], total=50_000, cash=20_000)  # partial
    sale(client, customer_id=b["id"], total=30_000, cash=0)  # full credit
    repay(client, customer_id=a["id"], amount=15_000)

    assert daily(client, "2026-11-28") == {
        "date": "2026-11-28",
        "timezone": "Asia/Kolkata",
        "total_sales_paise": 90_000,
        "cash_sales_paise": 30_000,
        "upi_sales_paise": 0,
        "credit_given_paise": 60_000,
        "sale_count": 3,
        "repayments_paise": 15_000,
        "cash_repayments_paise": 15_000,  # no method sent: cash, as before 2U
        "upi_repayments_paise": 0,
        "repayment_count": 1,
        **ZERO_REVERSALS,
        "net_sales_paise": 90_000,
        "net_cash_sales_paise": 30_000,
        "net_upi_sales_paise": 0,
        "net_credit_given_paise": 60_000,
        "net_repayments_paise": 15_000,
        "net_cash_repayments_paise": 15_000,
        "net_upi_repayments_paise": 0,
        "cash_collected_paise": 45_000,
        "upi_collected_paise": 0,
        "total_collected_paise": 45_000,
        "outstanding_end_of_day_paise": 45_000,
        "current_outstanding_paise": 45_000,
        "customers_with_outstanding": 2,
    }


def test_summary_never_claims_cash_in_hand(client: TestClient) -> None:
    assert not any("hand" in key for key in daily(client))


def test_repayments_are_not_sales(client: TestClient) -> None:
    c = register(client, "Ramesh", "Kumar")
    sale(client, customer_id=c["id"], total=10_000, cash=0)
    repay(client, customer_id=c["id"], amount=10_000)
    report = daily(client, "2026-11-28")
    assert report["total_sales_paise"] == 10_000
    assert report["cash_sales_paise"] == 0
    assert report["repayments_paise"] == 10_000
    assert report["cash_collected_paise"] == 10_000


def test_empty_day_is_all_zero(client: TestClient) -> None:
    report = daily(client, "2026-01-01")
    assert all(v == 0 for k, v in report.items() if k.endswith(("_paise", "_count")))


def test_day_boundaries_use_india_time(client: TestClient, clock: FakeClock) -> None:
    clock.set("2026-11-27T18:29:59")  # 23:59:59 IST on the 27th
    sale(client, total=1_000, cash=1_000)
    clock.set("2026-11-27T18:30:00")  # 00:00:00 IST on the 28th
    sale(client, total=2_000, cash=2_000)

    assert daily(client, "2026-11-27")["total_sales_paise"] == 1_000
    assert daily(client, "2026-11-28")["total_sales_paise"] == 2_000


def test_default_date_is_today_in_india(client: TestClient, clock: FakeClock) -> None:
    clock.set("2026-11-27T20:00:00")  # still the 27th in UTC, already the 28th in IST
    assert daily(client)["date"] == "2026-11-28"


def test_outstanding_end_of_day_vs_current(client: TestClient, clock: FakeClock) -> None:
    c = register(client, "Ramesh", "Kumar")
    clock.set("2026-11-26T06:00:00")
    sale(client, customer_id=c["id"], total=10_000, cash=0)
    clock.set("2026-11-28T06:00:00")
    sale(client, customer_id=c["id"], total=5_000, cash=0)
    repay(client, customer_id=c["id"], amount=3_000)

    for day, end_of_day in (("2026-11-26", 10_000), ("2026-11-27", 10_000), ("2026-11-28", 12_000)):
        report = daily(client, day)
        assert report["outstanding_end_of_day_paise"] == end_of_day
        assert report["current_outstanding_paise"] == 12_000


def test_same_day_reversal_is_a_separate_category(client: TestClient) -> None:
    c = register(client, "Ramesh", "Kumar")
    tx = sale(client, customer_id=c["id"], total=50_000, cash=20_000)["transaction"]
    sale(client, total=10_000, cash=10_000)
    post_reversal(client, tx["id"])

    report = daily(client, "2026-11-28")
    # Gross sales still show both sales; the reversal is reported on its own, as positive amounts.
    assert report["total_sales_paise"] == 60_000
    assert report["cash_sales_paise"] == 30_000
    assert report["credit_given_paise"] == 30_000
    assert report["reversal_count"] == 1
    assert report["reversed_sales_paise"] == 50_000
    assert report["reversed_cash_sales_paise"] == 20_000
    assert report["reversed_credit_paise"] == 30_000
    assert report["net_sales_paise"] == 10_000
    assert report["net_credit_given_paise"] == 0
    assert report["cash_collected_paise"] == 10_000
    assert report["current_outstanding_paise"] == 0
    assert all(v >= 0 for k, v in report.items() if k.endswith("_paise"))


def test_reversed_repayment_is_reported_separately(client: TestClient) -> None:
    c = register(client, "Ramesh", "Kumar")
    sale(client, customer_id=c["id"], total=10_000, cash=0)
    payment = repay(client, customer_id=c["id"], amount=4_000)["transaction"]
    post_reversal(client, payment["id"])

    report = daily(client, "2026-11-28")
    assert report["repayments_paise"] == 4_000
    assert report["reversed_repayments_paise"] == 4_000
    assert report["reversed_sales_paise"] == 0
    assert report["net_repayments_paise"] == 0
    assert report["cash_collected_paise"] == 0
    assert report["current_outstanding_paise"] == 10_000


def test_reversal_counts_on_the_day_it_is_recorded(client: TestClient, clock: FakeClock) -> None:
    c = register(client, "Ramesh", "Kumar")
    clock.set("2026-11-27T06:00:00")
    tx = sale(client, customer_id=c["id"], total=10_000, cash=4_000)["transaction"]
    clock.set("2026-11-28T06:00:00")
    post_reversal(client, tx["id"])

    day_one = daily(client, "2026-11-27")
    assert day_one["total_sales_paise"] == 10_000  # history is not rewritten
    assert day_one["reversal_count"] == 0
    assert day_one["outstanding_end_of_day_paise"] == 6_000

    day_two = daily(client, "2026-11-28")
    # No negative "sales": the correction appears under reversals.
    assert day_two["total_sales_paise"] == 0
    assert day_two["reversal_count"] == 1
    assert day_two["reversed_sales_paise"] == 10_000
    assert day_two["reversed_cash_sales_paise"] == 4_000
    assert day_two["net_sales_paise"] == -10_000
    assert day_two["cash_collected_paise"] == -4_000  # cash given back for the reversed sale
    assert day_two["outstanding_end_of_day_paise"] == 0


def test_outstanding_customers_sorted_by_balance(client: TestClient) -> None:
    a = register(client, "Ramesh", "Kumar")
    b = register(client, "Lakshmi", "Devi")
    register(client, "Zero", "Balance")
    sale(client, customer_id=a["id"], total=5_000, cash=0)
    sale(client, customer_id=b["id"], total=9_000, cash=0)
    rows = client.get("/api/reports/outstanding").json()
    assert [(r["customer"]["id"], r["balance_paise"]) for r in rows] == [
        (b["id"], 9_000),
        (a["id"], 5_000),
    ]
