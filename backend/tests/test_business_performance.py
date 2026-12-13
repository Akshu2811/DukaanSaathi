"""Monthly Profit & Loss ("My Business Performance"): GET /api/business-performance/monthly.

The test clock starts at Saturday 2026-11-28 11:30 IST, so November 2026 is the current month.
Every figure is checked by hand: gross profit = net sales − cost of products sold; net profit =
gross profit − other shop expenses. Purchases and customer payments are never sales or expenses.
"""

from typing import Any

from fastapi.testclient import TestClient

from tests.api import (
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
from tests.conftest import FakeClock

URL = "/api/business-performance/monthly"
NOV_2 = "2026-11-02T05:00:00"
NOV_10 = "2026-11-10T05:00:00"
NOV_28 = "2026-11-28T06:00:00"
OCT_5 = "2026-10-05T05:00:00"
OCT_20 = "2026-10-20T05:00:00"
SEP_10 = "2026-09-10T05:00:00"


def report(client: TestClient, *, shop: int | None = None, **params: Any) -> dict[str, Any]:
    response = client.get(URL, params=params, headers=headers(shop))
    assert response.status_code == 200, response.text
    return response.json()


def month(body: dict[str, Any], name: str) -> dict[str, Any]:
    return next(m for m in body["months"] if m["month"] == name)


def sell(client: TestClient, lines: list[tuple[dict, int, int]], *, cash: int | None = None,
         customer_id: int | None = None, shop: int | None = None) -> int:
    """A confirmed sale with product lines [(product, quantity_milli, line_total_paise)]."""
    total = sum(t for _, _, t in lines)
    paid = total if cash is None else cash
    body = {
        "customer_id": customer_id, "total_paise": total, "cash_paise": paid, "upi_paise": 0,
        "credit_paise": total - paid,
        "lines": [{"product_id": p["id"], "quantity_milli": q, "line_total_paise": t} for p, q, t in lines],
        "confirmed": True, "idempotency_key": new_key(), "identity_confirmed": True,
    }  # fmt: skip
    response = client.post("/api/ledger/sales", json=body, headers=headers(shop))
    assert response.status_code == 201, response.text
    return response.json()["transaction"]["id"]


def buy(client: TestClient, product: dict, qty: int, total: int, *, shop: int | None = None) -> dict[str, Any]:
    return purchase(client, shop=shop, lines=[{"product_id": product["id"], "quantity_milli": qty, "line_total_paise": total}],
                    paid_paise=total, paid_method="cash")


def rice_shop(client: TestClient, clock: FakeClock) -> dict[str, Any]:
    """Rice bought on 2 Nov: 10 kg for ₹400, so it costs ₹40 a kg."""
    clock.set(NOV_2)
    rice = create_product(client, "Rice", "kg")
    buy(client, rice, 10_000, 40_000)
    return rice


# --- Months and empty months ----------------------------------------------------------------------

def test_an_empty_shop_shows_six_zero_months_ending_with_the_current_one(client: TestClient) -> None:
    body = report(client)
    assert [m["month"] for m in body["months"]] == ["2026-06", "2026-07", "2026-08", "2026-09", "2026-10", "2026-11"]
    current = body["selected"]
    assert current["month"] == "2026-11" and current["is_current"] is True
    assert (current["from"], current["to"], current["days"], current["days_in_month"]) == ("2026-11-01", "2026-11-28", 28, 30)
    assert [m["is_current"] for m in body["months"]] == [False] * 5 + [True]
    for m in body["months"]:
        assert m["sales"]["net_sales_paise"] == 0 and m["expenses"]["total_paise"] == 0
        assert m["net_profit_paise"] == 0 and m["result"] == "no_activity" and m["profit_known"] is True
    assert body["reasons"] == []
    assert month(body, "2026-10")["to"] == "2026-10-31" and month(body, "2026-10")["days"] == 31


def test_a_past_month_and_its_history_can_be_chosen(client: TestClient) -> None:
    body = report(client, month="2026-02", history=3)
    assert [m["month"] for m in body["months"]] == ["2025-11", "2025-12", "2026-01", "2026-02"]
    assert body["selected"]["is_current"] is False and body["selected"]["days"] == 28
    assert body["comparison"]["basis"] == "full_month" and body["comparison"]["to"] == "2026-01-31"


def test_future_months_and_bad_input_are_refused(client: TestClient) -> None:
    assert error_code(client.get(URL, params={"month": "2026-12"})) == "MONTH_IN_FUTURE"
    for bad in ({"month": "2026-13"}, {"month": "26-11"}, {"month": "2026-1"}, {"history": 0}, {"history": 12}):
        response = client.get(URL, params=bad)
        assert response.status_code == 422 and error_code(response) == "VALIDATION_ERROR", bad


def test_month_boundaries_follow_the_business_timezone(client: TestClient, clock: FakeClock) -> None:
    rice = rice_shop(client, clock)
    clock.set("2026-10-31T19:00:00")  # 1 Nov 00:30 IST: a November sale
    sell(client, [(rice, 1_000, 6_000)])
    clock.set("2026-10-31T18:00:00")  # 31 Oct 23:30 IST: an October sale (purchase is dated 2 Nov)
    sell(client, [(rice, 1_000, 5_000)])
    clock.set(NOV_28)
    body = report(client)
    assert month(body, "2026-10")["sales"]["net_sales_paise"] == 5_000
    assert body["selected"]["sales"]["net_sales_paise"] == 6_000


# --- Exact figures --------------------------------------------------------------------------------

def test_a_profitable_month_has_exact_figures(client: TestClient, clock: FakeClock) -> None:
    rice = rice_shop(client, clock)
    clock.set(NOV_10)
    sell(client, [(rice, 5_000, 30_000)])  # 5 kg for ₹300; cost 5 × ₹40 = ₹200
    expense(client, category="rent", amount_paise=5_000, paid_method="cash")
    clock.set(NOV_28)
    m = report(client)["selected"]
    assert m["sales"]["net_sales_paise"] == 30_000 and m["sales"]["sale_count"] == 1
    assert m["cost_of_goods_paise"] == 20_000
    assert m["gross_profit_paise"] == 10_000
    assert m["expenses"]["total_paise"] == 5_000 and m["expenses"]["by_category"]["rent"] == 5_000
    assert m["total_costs_paise"] == 25_000
    assert m["net_profit_paise"] == 5_000 and m["result"] == "profit"
    assert m["purchases_paise"] == 40_000  # stock bought: shown, never a cost
    assert m["cost_coverage"]["sales_without_cost_paise"] == 0


def test_a_loss_making_month(client: TestClient, clock: FakeClock) -> None:
    rice = rice_shop(client, clock)
    clock.set(NOV_10)
    sell(client, [(rice, 2_000, 10_000)])  # ₹100; cost ₹80
    expense(client, category="electricity", amount_paise=12_000, paid_method="upi")
    clock.set(NOV_28)
    body = report(client)
    m = body["selected"]
    assert (m["gross_profit_paise"], m["net_profit_paise"], m["result"]) == (2_000, -10_000, "loss")
    assert body["reasons"][0]["effect"] == "hurt"


def test_expenses_without_sales_are_a_loss_and_say_why(client: TestClient, clock: FakeClock) -> None:
    clock.set(NOV_10)
    expense(client, category="rent", amount_paise=80_000, paid_method="cash")
    clock.set(NOV_28)
    body = report(client)
    m = body["selected"]
    assert m["sales"]["net_sales_paise"] == 0 and m["cost_of_goods_paise"] == 0
    assert m["net_profit_paise"] == -80_000 and m["result"] == "loss"
    assert {"code": "no_sales_with_expenses", "effect": "hurt", "amount_paise": 80_000} in body["reasons"]


def test_purchases_are_neither_expenses_nor_cost_until_sold(client: TestClient, clock: FakeClock) -> None:
    rice_shop(client, clock)
    clock.set(NOV_28)
    m = report(client)["selected"]
    assert m["purchases_paise"] == 40_000
    assert m["expenses"]["total_paise"] == 0 and m["cost_of_goods_paise"] == 0
    assert m["net_profit_paise"] == 0


def test_udhaar_and_partial_payments_count_once_as_sales(client: TestClient, clock: FakeClock) -> None:
    rice = rice_shop(client, clock)
    ramesh = register(client, "Ramesh", "Kumar")["id"]
    clock.set(NOV_10)
    sell(client, [(rice, 5_000, 30_000)], cash=10_000, customer_id=ramesh)  # ₹200 on udhaar
    repay(client, customer_id=ramesh, amount=10_000)  # a part payment is not a new sale
    clock.set(NOV_28)
    m = report(client)["selected"]
    assert m["sales"]["net_sales_paise"] == 30_000 and m["sales"]["credit_paise"] == 20_000
    assert m["net_profit_paise"] == 10_000


def test_a_sale_reversed_in_the_same_month_cancels_out(client: TestClient, clock: FakeClock) -> None:
    rice = rice_shop(client, clock)
    clock.set(NOV_10)
    kept = sell(client, [(rice, 1_000, 6_000)])
    undone = sell(client, [(rice, 2_000, 12_000)])
    assert post_reversal(client, undone).status_code == 201
    clock.set(NOV_28)
    m = report(client)["selected"]
    assert kept
    assert (m["sales"]["gross_sales_paise"], m["sales"]["reversed_sales_paise"], m["sales"]["net_sales_paise"]) == (18_000, 12_000, 6_000)
    assert m["cost_of_goods_paise"] == 4_000 and m["net_profit_paise"] == 2_000
    assert m["sales"]["reversal_count"] == 1


def test_a_sale_reversed_next_month_lowers_that_month_with_its_own_cost(client: TestClient, clock: FakeClock) -> None:
    clock.set(OCT_5)
    rice = create_product(client, "Rice", "kg")
    buy(client, rice, 10_000, 40_000)  # ₹40 a kg
    sale_id = sell(client, [(rice, 2_000, 12_000)])
    clock.set(NOV_2)
    buy(client, rice, 10_000, 60_000)  # the average is now ₹50 a kg, but the reversal keeps ₹40
    clock.set(NOV_10)
    assert post_reversal(client, sale_id).status_code == 201
    clock.set(NOV_28)
    body = report(client)
    october, november = month(body, "2026-10"), body["selected"]
    assert (october["sales"]["net_sales_paise"], october["cost_of_goods_paise"], october["net_profit_paise"]) == (12_000, 8_000, 4_000)
    assert (november["sales"]["net_sales_paise"], november["cost_of_goods_paise"], november["net_profit_paise"]) == (-12_000, -8_000, -4_000)


def test_reversed_expenses_and_purchases_are_not_counted(client: TestClient, clock: FakeClock) -> None:
    rice = rice_shop(client, clock)
    clock.set(NOV_10)
    wrong = expense(client, category="rent", amount_paise=9_000, paid_method="cash")
    response = client.post(f"/api/expenses/{wrong['id']}/reversal",
                           json={"reason": "typo", "confirmed": True, "idempotency_key": new_key()})
    assert response.status_code == 201, response.text
    mistake = buy(client, rice, 10_000, 100_000)  # ₹100 a kg, then reversed: never part of the cost
    response = client.post(f"/api/purchases/{mistake['id']}/reversal",
                           json={"reason": "typo", "confirmed": True, "idempotency_key": new_key()})
    assert response.status_code == 201, response.text
    sell(client, [(rice, 1_000, 6_000)])
    clock.set(NOV_28)
    m = report(client)["selected"]
    assert m["expenses"]["total_paise"] == 0 and m["expenses"]["count"] == 0
    assert m["cost_of_goods_paise"] == 4_000 and m["purchases_paise"] == 40_000


# --- Cost of products sold ------------------------------------------------------------------------

def test_cost_is_the_weighted_average_of_the_stock_on_hand(client: TestClient, clock: FakeClock) -> None:
    rice = rice_shop(client, clock)  # 10 kg for ₹400 on 2 Nov
    clock.set(NOV_10)
    sell(client, [(rice, 1_000, 6_000)])  # cost ₹40; 9 kg worth ₹360 left
    clock.set("2026-11-12T05:00:00")
    buy(client, rice, 20_000, 110_000)  # 29 kg worth ₹1,460 on the shelf
    sell(client, [(rice, 3_000, 18_000)])  # 3 × ₹1,460 / 29 = ₹151.03
    clock.set(NOV_28)
    m = report(client)["selected"]
    assert m["cost_of_goods_paise"] == 4_000 + 15_103
    rice_row = next(p for p in m["products"] if p["name"] == "Rice")
    assert (rice_row["sales_paise"], rice_row["cost_paise"], rice_row["profit_paise"]) == (24_000, 19_103, 4_897)


def test_untracked_products_cost_their_purchases_up_to_the_day_of_the_sale(client: TestClient, clock: FakeClock) -> None:
    clock.set(NOV_2)
    tea = create_product(client, "Loose Tea", "kg", track_stock=False)
    buy(client, tea, 2_000, 60_000)  # ₹300 a kg
    clock.set(NOV_10)
    sell(client, [(tea, 1_000, 40_000)])
    clock.set("2026-11-12T05:00:00")
    buy(client, tea, 2_000, 100_000)  # the average is now ₹400 a kg, for later sales only
    sell(client, [(tea, 1_000, 50_000)])
    clock.set(NOV_28)
    assert report(client)["selected"]["cost_of_goods_paise"] == 30_000 + 40_000


def test_stock_adjustments_keep_the_average_cost(client: TestClient, clock: FakeClock) -> None:
    rice = rice_shop(client, clock)  # 10 kg for ₹400
    clock.set(NOV_10)
    response = client.post("/api/inventory/adjustments", json={
        "product_id": rice["id"], "kind": "adjustment", "delta_milli": -2_000, "reason": "damaged",
        "confirmed": True, "idempotency_key": new_key()})
    assert response.status_code == 201, response.text
    sell(client, [(rice, 2_000, 12_000)])  # still ₹40 a kg; the damaged rice is not a sale's cost
    clock.set(NOV_28)
    m = report(client)["selected"]
    assert m["cost_of_goods_paise"] == 8_000 and m["net_profit_paise"] == 4_000


def test_costs_round_to_whole_paise_without_floats(client: TestClient, clock: FakeClock) -> None:
    clock.set(NOV_2)
    dal = create_product(client, "Dal", "kg")
    buy(client, dal, 3_000, 10_000)  # ₹33.333… a kg
    sell(client, [(dal, 1_000, 5_000)])
    clock.set(NOV_28)
    assert report(client)["selected"]["cost_of_goods_paise"] == 3_333


def test_a_product_never_bought_uses_its_cost_price(client: TestClient, clock: FakeClock) -> None:
    clock.set(NOV_2)
    maggi = create_product(client, "Maggi", "packet", cost_price_paise=1_200, selling_price_paise=1_400)
    opening_stock(client, maggi["id"], 50_000)
    sell(client, [(maggi, 10_000, 14_000)])
    clock.set(NOV_28)
    m = report(client)["selected"]
    assert m["cost_of_goods_paise"] == 12_000 and m["net_profit_paise"] == 2_000


def test_profit_is_not_shown_when_some_costs_are_unknown(client: TestClient, clock: FakeClock) -> None:
    rice = rice_shop(client, clock)
    clock.set(NOV_10)
    soap = create_product(client, "Soap", "piece")  # no purchase, no cost price
    opening_stock(client, soap["id"], 10_000)
    sell(client, [(rice, 1_000, 6_000), (soap, 2_000, 8_000)])
    sale(client, total=5_000, cash=5_000)  # a sale without products
    clock.set(NOV_28)
    body = report(client)
    m = body["selected"]
    assert m["sales"]["net_sales_paise"] == 19_000
    assert m["profit_known"] is False and m["result"] == "unknown"
    assert m["cost_of_goods_paise"] is None and m["gross_profit_paise"] is None and m["net_profit_paise"] is None
    assert m["known_cost_of_goods_paise"] == 4_000
    assert m["cost_coverage"] == {"sales_without_cost_paise": 13_000, "sales_without_products": 1,
                                  "lines_without_cost": 1, "products_without_cost": ["Soap"]}
    assert body["reasons"][0]["code"] == "costs_unknown"
    assert all(r["code"] not in ("product_costs_up", "product_costs_down") for r in body["reasons"])


def test_an_uncosted_sale_reversed_in_the_same_month_does_not_hide_profit(client: TestClient, clock: FakeClock) -> None:
    rice = rice_shop(client, clock)
    clock.set(NOV_10)
    sell(client, [(rice, 1_000, 6_000)])
    wrong = sale(client, total=5_000, cash=5_000)["transaction"]["id"]
    assert post_reversal(client, wrong).status_code == 201
    clock.set(NOV_28)
    m = report(client)["selected"]
    assert m["profit_known"] is True and m["net_profit_paise"] == 2_000


def test_month_sales_equal_the_sum_of_the_daily_reports(client: TestClient, clock: FakeClock) -> None:
    rice = rice_shop(client, clock)
    for day in ("03", "07", "15"):
        clock.set(f"2026-11-{day}T05:00:00")
        sell(client, [(rice, 1_000, 6_000)])
    undone = sell(client, [(rice, 1_000, 6_000)])
    clock.set("2026-11-20T05:00:00")
    assert post_reversal(client, undone).status_code == 201
    clock.set(NOV_28)
    daily = sum(client.get("/api/reports/daily", params={"date": f"2026-11-{d:02d}"}).json()["net_sales_paise"]
                for d in range(1, 29))
    assert report(client)["selected"]["sales"]["net_sales_paise"] == daily == 18_000


# --- Comparison and reasons -----------------------------------------------------------------------

def _two_months(client: TestClient, clock: FakeClock) -> None:
    """October: ₹600 of rice sold (cost ₹400), rent ₹100. November: ₹900 sold (cost ₹600),
    rent ₹100 and repairs ₹50."""
    clock.set(OCT_5)
    rice = create_product(client, "Rice", "kg")
    buy(client, rice, 50_000, 200_000)  # ₹40 a kg
    clock.set(OCT_20)
    sell(client, [(rice, 10_000, 60_000)])
    expense(client, category="rent", amount_paise=10_000, paid_method="cash")
    clock.set(NOV_10)
    sell(client, [(rice, 15_000, 90_000)])
    expense(client, category="rent", amount_paise=10_000, paid_method="cash")
    expense(client, category="maintenance", amount_paise=5_000, paid_method="upi")
    clock.set(NOV_28)


def test_monthly_comparison_lists_every_month(client: TestClient, clock: FakeClock) -> None:
    _two_months(client, clock)
    body = report(client, history=3)
    rows = {m["month"]: (m["sales"]["net_sales_paise"], m["expenses"]["total_paise"], m["net_profit_paise"]) for m in body["months"]}
    assert rows == {"2026-08": (0, 0, 0), "2026-09": (0, 0, 0), "2026-10": (60_000, 10_000, 10_000),
                    "2026-11": (90_000, 15_000, 15_000)}
    assert "products" not in body["months"][0]


def test_a_finished_month_is_compared_with_the_whole_previous_month(client: TestClient, clock: FakeClock) -> None:
    _two_months(client, clock)
    clock.set("2026-12-03T05:00:00")
    body = report(client, month="2026-11")
    c = body["comparison"]
    assert c["basis"] == "full_month" and (c["from"], c["to"]) == ("2026-10-01", "2026-10-31")
    assert (c["net_sales_paise"], c["sales_change_paise"], c["sales_change_percent"]) == (60_000, 30_000, 50)
    codes = {r["code"]: r for r in body["reasons"]}
    assert codes["sales_up"]["change_paise"] == 30_000 and codes["sales_up"]["percent"] == 50
    assert codes["expenses_up"]["change_paise"] == 5_000
    assert codes["expenses_up"]["category"] == "maintenance"
    assert codes["top_product"]["product"] == "Rice" and codes["top_product"]["profit_paise"] == 30_000
    assert "product_costs_up" not in codes and "product_costs_down" not in codes  # ₹66.67 per ₹100 both months
    assert [r["effect"] for r in body["reasons"]][:2] == ["helped", "helped"]  # a profit: what helped first


def test_the_current_month_is_compared_with_the_same_days_of_last_month(client: TestClient, clock: FakeClock) -> None:
    clock.set(OCT_5)
    rice = create_product(client, "Rice", "kg")
    buy(client, rice, 50_000, 200_000)
    sell(client, [(rice, 1_000, 6_000)])  # 5 Oct: inside the first 10 days
    clock.set(OCT_20)
    sell(client, [(rice, 1_000, 6_000)])  # 20 Oct: after them
    clock.set(NOV_10)  # today is 10 Nov
    sell(client, [(rice, 2_000, 12_000)])
    body = report(client)
    c = body["comparison"]
    assert body["selected"]["is_current"] and body["selected"]["days"] == 10
    assert c["basis"] == "same_days" and (c["from"], c["to"]) == ("2026-10-01", "2026-10-10")
    assert (c["net_sales_paise"], c["sales_change_paise"], c["sales_change_percent"]) == (6_000, 6_000, 100)


def test_cost_share_changes_and_low_margin_products_are_explained(client: TestClient, clock: FakeClock) -> None:
    clock.set(OCT_5)
    rice = create_product(client, "Rice", "kg")
    sugar = create_product(client, "Sugar", "kg")
    buy(client, rice, 100_000, 400_000)  # ₹40 a kg
    buy(client, sugar, 100_000, 420_000)  # ₹42 a kg
    sell(client, [(rice, 10_000, 60_000)])  # October: ₹400 cost in every ₹600
    clock.set(NOV_10)
    sell(client, [(rice, 5_000, 30_000), (sugar, 10_000, 45_000)])  # sugar earns ₹3 per kg
    clock.set(NOV_28)
    body = report(client, month="2026-11")
    codes = {r["code"]: r for r in body["reasons"]}
    # November: cost ₹200 + ₹420 = ₹620 of ₹750 → ₹82.67 per ₹100; October ₹66.67.
    assert codes["product_costs_up"]["current_per_100_paise"] == 8_267
    assert codes["product_costs_up"]["previous_per_100_paise"] == 6_667
    assert codes["low_margin_product"]["product"] == "Sugar"
    assert codes["low_margin_product"]["per_100_paise"] == 667


def test_products_sold_below_cost_are_named(client: TestClient, clock: FakeClock) -> None:
    rice = rice_shop(client, clock)
    clock.set(NOV_10)
    sell(client, [(rice, 2_000, 6_000)])  # ₹60 for goods that cost ₹80
    clock.set(NOV_28)
    codes = {r["code"]: r for r in report(client)["reasons"]}
    assert codes["sold_below_cost"]["products"] == ["Rice"]
    assert "top_product" not in codes


# --- Shop isolation -------------------------------------------------------------------------------

def test_each_shop_sees_only_its_own_figures(client: TestClient, clock: FakeClock) -> None:
    rice = rice_shop(client, clock)
    other = new_shop(client)
    clock.set(NOV_2)
    their_dal = create_product(client, "Dal", "kg", shop=other)
    buy(client, their_dal, 10_000, 90_000, shop=other)
    clock.set(NOV_10)
    sell(client, [(rice, 1_000, 6_000)])
    sell(client, [(their_dal, 1_000, 15_000)], shop=other)
    expense(client, shop=other, category="rent", amount_paise=70_000, paid_method="cash")
    clock.set(NOV_28)
    mine, theirs = report(client)["selected"], report(client, shop=other)["selected"]
    assert (mine["sales"]["net_sales_paise"], mine["expenses"]["total_paise"], mine["net_profit_paise"]) == (6_000, 0, 2_000)
    assert (theirs["sales"]["net_sales_paise"], theirs["cost_of_goods_paise"], theirs["net_profit_paise"]) == (15_000, 9_000, -64_000)
    assert [p["name"] for p in mine["products"]] == ["Rice"]
    refused = client.get(URL, headers={"X-Shop-Id": str(other)})
    assert refused.status_code == 403


def test_signed_out_requests_are_refused(anonymous_client: TestClient) -> None:
    assert anonymous_client.get(URL).status_code == 401


def test_the_report_writes_nothing(client: TestClient, clock: FakeClock) -> None:
    _two_months(client, clock)
    before = client.get("/api/audit-events").json()
    report(client)
    report(client, month="2026-10", history=11)
    assert client.get("/api/audit-events").json() == before
