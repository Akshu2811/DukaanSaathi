"""Day 2, Phase 2: SmartStock (read-only stock intelligence).

Stock comes from the existing movements (inventory/stock.py); units sold are the confirmed sale
movements in the last 30 business days that were not reversed; nothing is ever written.
The test clock defaults to 2026-11-28 11:30 IST (06:00 UTC), so "today" is 2026-11-28 and the
30-day window starts on 2026-10-30.
"""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.api import (
    create_product,
    error_code,
    headers,
    new_key,
    new_shop,
    opening_stock,
    post_adjustment,
    post_reversal,
    purchase,
    stock,
)
from tests.assistant_helpers import business_snapshot
from tests.conftest import FakeClock

OVERVIEW = "/api/smartstock/overview"


def detail(client: TestClient, product_id: int, *, shop: int | None = None) -> Any:
    return client.get(f"/api/smartstock/products/{product_id}", headers=headers(shop))


def overview(client: TestClient, *, shop: int | None = None) -> dict[str, Any]:
    response = client.get(OVERVIEW, headers=headers(shop))
    assert response.status_code == 200, response.text
    return response.json()


def entry(client: TestClient, product_id: int) -> dict[str, Any]:
    response = detail(client, product_id)
    assert response.status_code == 200, response.text
    return response.json()


def sell(client: TestClient, product: dict, qty_milli: int, total: int = 1_000) -> int:
    """A confirmed walk-in cash sale with one product line; returns the transaction id."""
    response = client.post(
        "/api/ledger/sales",
        json={
            "total_paise": total,
            "cash_paise": total,
            "lines": [{"product_id": product["id"], "quantity_milli": qty_milli, "line_total_paise": total}],
            "confirmed": True,
            "idempotency_key": new_key(),
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["transaction"]["id"]


def product_with_history(
    client: TestClient, clock: FakeClock, name: str = "Maggi", *, opening: int = 50_000,
    since: str = "2026-11-19T04:00:00", threshold: int | None = 10_000, unit: str = "packet",
) -> dict[str, Any]:
    """A product whose stock history starts on `since` (UTC); the clock is left at that moment."""
    fields: dict[str, Any] = {} if threshold is None else {"low_stock_threshold_milli": threshold}
    product = create_product(client, name, unit, **fields)
    clock.set(since)
    opening_stock(client, product["id"], opening)
    return product


TODAY = "2026-11-28T06:00:00"


# --- Empty states ------------------------------------------------------------------------------

def test_an_empty_shop_has_a_clear_empty_state(client: TestClient) -> None:
    body = overview(client)
    assert body["empty_state"] == "no_products" and body["products"] == []
    assert body["summary"] == {
        "tracked_products": 0, "low_stock": 0, "out_of_stock": 0, "no_threshold": 0,
        "with_stockout_estimate": 0, "reorder_recommended": 0,
    }
    assert (body["as_of"], body["lookback_days"], body["min_history_days"]) == ("2026-11-28", 30, 7)
    assert body["timezone"] == "Asia/Kolkata"


def test_products_without_sales_say_so(client: TestClient) -> None:
    product = create_product(client, "Rice", "kg", low_stock_threshold_milli=5_000)
    opening_stock(client, product["id"], 20_000)
    body = overview(client)
    assert body["empty_state"] == "no_sales_history"
    assert body["summary"]["tracked_products"] == 1


# --- Eligibility -------------------------------------------------------------------------------

def test_only_active_stock_tracked_products_are_included(client: TestClient) -> None:
    tracked = create_product(client, "Maggi", low_stock_threshold_milli=5_000)
    untracked = create_product(client, "Carry bag", track_stock=False)
    inactive = create_product(client, "Old soap")
    assert client.patch(f"/api/products/{inactive['id']}", json={"is_active": False}).status_code == 200
    body = overview(client)
    assert [p["product_id"] for p in body["products"]] == [tracked["id"]]
    assert body["summary"]["tracked_products"] == 1
    for product, reason in ((untracked, "not_tracked"), (inactive, "inactive")):
        response = detail(client, product["id"])
        assert response.status_code == 409, response.text
        assert error_code(response) == "SMARTSTOCK_NOT_ELIGIBLE"
        assert response.json()["error"]["details"]["reason"] == reason


def test_a_missing_threshold_is_never_invented(client: TestClient) -> None:
    product = create_product(client, "Dal", "kg")  # no threshold
    opening_stock(client, product["id"], 3_000)
    got = entry(client, product["id"])
    assert got["low_stock_threshold_milli"] is None
    assert got["stock_status"] == "no_threshold"
    assert got["reorder"]["state"] == "no_threshold" and got["reorder"]["quantity_milli"] is None
    assert "no low-stock threshold" in got["reorder"]["explanation"].lower()
    assert overview(client)["summary"]["no_threshold"] == 1


# --- Stock status ------------------------------------------------------------------------------

@pytest.mark.parametrize(
    ("opening", "threshold", "status"),
    [
        (None, 5_000, "out_of_stock"),  # no movements at all: stock 0
        (None, None, "out_of_stock"),  # out of stock even without a threshold
        (3_000, 5_000, "low_stock"),
        (5_000, 5_000, "low_stock"),  # at the threshold counts as low (same rule as /products/low-stock)
        (8_000, 5_000, "above_threshold"),
    ],
)
def test_stock_status(client: TestClient, opening: int | None, threshold: int | None, status: str) -> None:
    fields = {} if threshold is None else {"low_stock_threshold_milli": threshold}
    product = create_product(client, "Maggi", **fields)
    if opening is not None:
        opening_stock(client, product["id"], opening)
    got = entry(client, product["id"])
    assert got["stock_status"] == status
    assert got["stock_milli"] == (opening or 0)


def test_stock_is_the_sum_of_movements(client: TestClient, clock: FakeClock) -> None:
    rice = product_with_history(client, clock, "Rice", opening=10_000, unit="kg", threshold=None)
    post_adjustment(client, product_id=rice["id"], kind="adjustment", delta_milli=-2_000, reason="spilled")
    purchase(client, lines=[{"product_id": rice["id"], "quantity_milli": 5_000, "line_total_paise": 20_000}],
             paid_paise=20_000, paid_method="cash")
    sell(client, rice, 3_000)
    clock.set(TODAY)
    got = entry(client, rice["id"])
    assert got["stock_milli"] == 10_000 == stock(client, rice["id"])  # the one authoritative figure


def test_summary_and_details_agree(client: TestClient, clock: FakeClock) -> None:
    out = create_product(client, "Out", low_stock_threshold_milli=2_000)
    low = create_product(client, "Low", low_stock_threshold_milli=10_000)
    ok = create_product(client, "Ok", low_stock_threshold_milli=1_000)
    none = create_product(client, "None")
    for product, qty in ((low, 4_000), (ok, 9_000), (none, 9_000)):
        opening_stock(client, product["id"], qty)
    body = overview(client)
    by_id = {p["product_id"]: p for p in body["products"]}
    for product in (out, low, ok, none):
        assert by_id[product["id"]] == entry(client, product["id"])  # identical entries
    s = body["summary"]
    statuses = [p["stock_status"] for p in body["products"]]
    assert (s["out_of_stock"], s["low_stock"], s["no_threshold"]) == (
        statuses.count("out_of_stock"), statuses.count("low_stock"), statuses.count("no_threshold")
    ) == (1, 1, 1)
    assert s["reorder_recommended"] == sum(p["reorder"]["state"] == "recommended" for p in body["products"]) == 2
    assert [p["product_id"] for p in body["products"]][:2] == [out["id"], low["id"]]  # most urgent first


# --- Average daily sales -----------------------------------------------------------------------

def test_confirmed_sales_give_the_average(client: TestClient, clock: FakeClock) -> None:
    maggi = product_with_history(client, clock, since="2026-11-19T04:00:00")  # 10 business days to today
    clock.set("2026-11-20T06:00:00")
    sell(client, maggi, 2_000)
    clock.set("2026-11-25T06:00:00")
    sell(client, maggi, 4_000)
    clock.set(TODAY)
    sales = entry(client, maggi["id"])["sales"]
    assert sales == {
        "window_start": "2026-10-30", "window_end": "2026-11-28", "first_stock_date": "2026-11-19",
        "days_observed": 10, "units_sold_milli": 6_000, "average_daily_sales_milli": 600,
        "history": "sufficient",
    }


def test_pending_sales_are_not_counted(client: TestClient, clock: FakeClock) -> None:
    from tests.assistant_helpers import Chat

    maggi = product_with_history(client, clock)
    clock.set(TODAY)
    preview = client.post("/api/ledger/sales/preview", json={
        "total_paise": 1_000, "cash_paise": 1_000,
        "lines": [{"product_id": maggi["id"], "quantity_milli": 2_000, "line_total_paise": 1_000}],
    })
    assert preview.status_code == 200, preview.text
    chat = Chat(client)
    chat.send("Walk-in sold 2 packets of Maggi for 20 cash")  # a chat preview, never confirmed
    assert entry(client, maggi["id"])["sales"]["units_sold_milli"] == 0


def test_reversed_sales_are_not_counted(client: TestClient, clock: FakeClock) -> None:
    maggi = product_with_history(client, clock)
    clock.set("2026-11-20T06:00:00")
    kept = sell(client, maggi, 1_000)
    undone = sell(client, maggi, 5_000)
    clock.set(TODAY)
    assert post_reversal(client, undone).status_code == 201
    got = entry(client, maggi["id"])
    assert got["sales"]["units_sold_milli"] == 1_000
    assert got["stock_milli"] == 49_000  # the reversal put the 5 packets back
    assert kept != undone


def test_purchases_and_adjustments_are_not_sales(client: TestClient, clock: FakeClock) -> None:
    maggi = product_with_history(client, clock)
    clock.set("2026-11-21T06:00:00")
    purchase(client, lines=[{"product_id": maggi["id"], "quantity_milli": 10_000, "line_total_paise": 10_000}],
             paid_paise=0)
    post_adjustment(client, product_id=maggi["id"], kind="adjustment", delta_milli=-3_000, reason="damaged")
    clock.set(TODAY)
    got = entry(client, maggi["id"])
    assert got["sales"]["units_sold_milli"] == 0
    assert got["sales"]["average_daily_sales_milli"] == 0
    assert got["stock_milli"] == 57_000


def test_no_sales_with_enough_history_is_zero_not_missing(client: TestClient, clock: FakeClock) -> None:
    maggi = product_with_history(client, clock)
    clock.set(TODAY)
    got = entry(client, maggi["id"])
    assert got["sales"]["history"] == "sufficient" and got["sales"]["average_daily_sales_milli"] == 0
    assert got["stockout"]["state"] == "no_recent_sales"
    assert got["stockout"]["days_remaining"] is None and got["stockout"]["estimated_date"] is None


def test_the_window_follows_business_dates(client: TestClient, clock: FakeClock) -> None:
    maggi = product_with_history(client, clock, since="2026-10-01T04:00:00")
    clock.set("2026-10-29T18:29:00")  # 29 Oct 23:59 IST: the day before the window
    sell(client, maggi, 7_000)
    clock.set("2026-10-29T18:31:00")  # 30 Oct 00:01 IST: the window's first day
    sell(client, maggi, 3_000)
    clock.set("2026-11-28T18:29:00")  # 28 Nov 23:59 IST: still today
    sell(client, maggi, 1_000)
    clock.set(TODAY)  # back to 11:30 IST: the 23:59 sale is in the future of the clock, not yet visible
    sales = entry(client, maggi["id"])["sales"]
    assert sales["days_observed"] == 30  # the product had stock before the window
    assert sales["units_sold_milli"] == 3_000
    clock.set("2026-11-28T18:30:00")  # 29 Nov 00:00 IST: a new business day, the window moves
    sales = entry(client, maggi["id"])["sales"]
    assert sales["window_start"] == "2026-10-31" and sales["units_sold_milli"] == 1_000


def test_days_before_the_first_stock_are_not_counted(client: TestClient, clock: FakeClock) -> None:
    maggi = product_with_history(client, clock, since="2026-11-21T04:00:00")  # 8 business days
    clock.set("2026-11-22T06:00:00")
    sell(client, maggi, 4_000)
    clock.set(TODAY)
    sales = entry(client, maggi["id"])["sales"]
    assert (sales["days_observed"], sales["average_daily_sales_milli"]) == (8, 500)


# --- Stockout estimate -------------------------------------------------------------------------

def test_stockout_estimate_with_enough_history(client: TestClient, clock: FakeClock) -> None:
    maggi = product_with_history(client, clock, opening=13_000, since="2026-11-19T04:00:00")
    clock.set("2026-11-20T06:00:00")
    sell(client, maggi, 3_000)
    clock.set(TODAY)
    got = entry(client, maggi["id"])
    assert got["sales"]["average_daily_sales_milli"] == 300  # 3 packets / 10 days
    s = got["stockout"]
    # 10 packets left at 0.3 a day: 33.33 days, rounded DOWN to 33 (never optimistic).
    assert (s["state"], s["days_remaining"], s["estimated_date"], s["is_estimate"]) == (
        "estimated", 33, "2026-12-31", True
    )
    assert "estimate" in s["explanation"].lower()


def test_average_is_rounded_half_up_to_a_thousandth(client: TestClient, clock: FakeClock) -> None:
    maggi = product_with_history(client, clock, since="2026-11-22T04:00:00")  # 7 days
    clock.set("2026-11-23T06:00:00")
    sell(client, maggi, 1_000)
    clock.set(TODAY)
    assert entry(client, maggi["id"])["sales"]["average_daily_sales_milli"] == 143  # 1000 / 7 = 142.857


def test_too_little_history_gives_no_estimate(client: TestClient, clock: FakeClock) -> None:
    maggi = product_with_history(client, clock, since="2026-11-26T04:00:00")  # 3 days
    clock.set("2026-11-27T06:00:00")
    sell(client, maggi, 5_000)
    clock.set(TODAY)
    got = entry(client, maggi["id"])
    assert got["sales"]["history"] == "insufficient_history"
    assert got["sales"]["days_observed"] == 3 and got["sales"]["units_sold_milli"] == 5_000
    assert got["sales"]["average_daily_sales_milli"] is None
    assert got["stockout"]["state"] == "insufficient_history" and got["stockout"]["days_remaining"] is None
    assert "7" in got["stockout"]["explanation"]


def test_zero_stock_is_out_now(client: TestClient, clock: FakeClock) -> None:
    maggi = product_with_history(client, clock, opening=4_000)
    clock.set("2026-11-20T06:00:00")
    sell(client, maggi, 4_000)
    clock.set(TODAY)
    got = entry(client, maggi["id"])
    assert got["stock_status"] == "out_of_stock"
    assert (got["stockout"]["state"], got["stockout"]["days_remaining"]) == ("out_of_stock", 0)


def test_a_product_never_stocked_has_no_history(client: TestClient) -> None:
    product = create_product(client, "New item", low_stock_threshold_milli=2_000)
    got = entry(client, product["id"])
    assert got["sales"]["history"] == "no_stock_history" and got["sales"]["days_observed"] == 0
    assert got["sales"]["first_stock_date"] is None
    assert got["stockout"]["state"] == "out_of_stock"


# --- Reorder recommendation --------------------------------------------------------------------

def test_reorder_brings_stock_back_to_the_threshold(client: TestClient) -> None:
    product = create_product(client, "Rice", "kg", low_stock_threshold_milli=10_000)
    opening_stock(client, product["id"], 3_500)
    r = entry(client, product["id"])["reorder"]
    assert (r["state"], r["quantity_milli"]) == ("recommended", 6_500)
    assert r["explanation"] == (
        "Stock is 3.5 kg, below the low-stock threshold of 10 kg. "
        "Buying 6.5 kg brings it back to the threshold. No purchase has been created."
    )


def test_reorder_when_out_of_stock_is_the_whole_threshold(client: TestClient) -> None:
    product = create_product(client, "Maggi", low_stock_threshold_milli=12_000)
    r = entry(client, product["id"])["reorder"]
    assert (r["state"], r["quantity_milli"]) == ("recommended", 12_000)


@pytest.mark.parametrize(("opening", "state", "quantity"), [(5_000, "at_threshold", 0), (9_000, "not_needed", 0)])
def test_no_reorder_at_or_above_the_threshold(client: TestClient, opening: int, state: str, quantity: int) -> None:
    product = create_product(client, "Maggi", low_stock_threshold_milli=5_000)
    opening_stock(client, product["id"], opening)
    r = entry(client, product["id"])["reorder"]
    assert (r["state"], r["quantity_milli"]) == (state, quantity)


def test_smartstock_never_creates_a_purchase_or_writes_anything(client: TestClient, db: Session, clock: FakeClock) -> None:
    maggi = product_with_history(client, clock, opening=3_000)
    clock.set("2026-11-20T06:00:00")
    sell(client, maggi, 1_000)
    clock.set(TODAY)
    db.rollback()
    before = business_snapshot(db)
    for _ in range(2):
        overview(client)
        entry(client, maggi["id"])
    assert business_snapshot(db) == before  # no purchase, movement, sale, expense or audit row


def test_the_existing_low_stock_list_is_unchanged(client: TestClient) -> None:
    low = create_product(client, "Low", low_stock_threshold_milli=10_000)
    opening_stock(client, low["id"], 2_000)
    out = create_product(client, "Out", low_stock_threshold_milli=1_000)
    listed = client.get("/api/products/low-stock").json()
    assert [p["id"] for p in listed] == [out["id"], low["id"]]  # out first, as before
    assert {p["stock_status"] for p in listed} == {"out", "low"}


# --- Security and isolation --------------------------------------------------------------------

def test_another_shop_sees_none_of_it(client: TestClient, clock: FakeClock) -> None:
    maggi = product_with_history(client, clock)
    clock.set(TODAY)
    other = new_shop(client)
    assert overview(client, shop=other)["products"] == []
    response = detail(client, maggi["id"], shop=other)
    assert response.status_code == 404 and error_code(response) == "PRODUCT_NOT_FOUND"
    spoof = client.get(OVERVIEW, headers={"X-Shop-Id": str(other)})  # shop 1's session, claiming shop 2
    assert spoof.status_code == 403 and error_code(spoof) == "SHOP_ACCESS_DENIED"


def test_signed_out_requests_are_refused(anonymous_client: TestClient) -> None:
    for path in (OVERVIEW, "/api/smartstock/products/1"):
        response = anonymous_client.get(path)
        assert response.status_code == 401 and error_code(response) == "NOT_AUTHENTICATED"


def test_an_unknown_product_is_not_found(client: TestClient) -> None:
    response = detail(client, 999)
    assert response.status_code == 404 and error_code(response) == "PRODUCT_NOT_FOUND"


# --- Reversed-sale regression (verification before approval) ----------------------------------
# Every case: Maggi stocked on 19 Nov (10 business days to 28 Nov), sales on 20 Nov.

def _movements(db: Session, product_id: int) -> list[tuple[Any, ...]]:
    from sqlalchemy import text

    try:
        return [tuple(r) for r in db.execute(text(
            "SELECT id, kind, quantity_delta_milli, reverses_id FROM stock_movements WHERE product_id = :p ORDER BY id"
        ), {"p": product_id})]
    finally:
        db.rollback()


def test_case_a_a_confirmed_sale_counts(client: TestClient, clock: FakeClock) -> None:
    maggi = product_with_history(client, clock)
    clock.set("2026-11-20T06:00:00")
    sell(client, maggi, 5_000)
    clock.set(TODAY)
    sales = entry(client, maggi["id"])["sales"]
    assert (sales["units_sold_milli"], sales["days_observed"], sales["average_daily_sales_milli"]) == (5_000, 10, 500)


def test_case_b_a_reversed_sale_counts_nothing(client: TestClient, db: Session, clock: FakeClock) -> None:
    maggi = product_with_history(client, clock)
    clock.set("2026-11-20T06:00:00")
    tx = sell(client, maggi, 5_000)
    clock.set("2026-11-21T06:00:00")  # reversed the next day
    assert post_reversal(client, tx).status_code == 201
    clock.set(TODAY)
    # The ledger reversal wrote a reversal movement pointing at the sale movement (Round 2 semantics unchanged).
    moves = _movements(db, maggi["id"])
    sale_move = next(m for m in moves if m[1] == "sale")
    assert ("reversal", 5_000, sale_move[0]) in [(m[1], m[2], m[3]) for m in moves]
    got = entry(client, maggi["id"])
    assert (got["sales"]["units_sold_milli"], got["sales"]["average_daily_sales_milli"]) == (0, 0)
    assert got["stock_milli"] == 50_000
    assert got["stockout"]["state"] == "no_recent_sales"


def test_case_c_a_pending_sale_never_confirmed_counts_nothing(client: TestClient, db: Session, clock: FakeClock) -> None:
    from tests.assistant_helpers import Chat

    maggi = product_with_history(client, clock)
    clock.set("2026-11-20T06:00:00")
    assert client.post("/api/ledger/sales/preview", json={
        "total_paise": 1_000, "cash_paise": 1_000,
        "lines": [{"product_id": maggi["id"], "quantity_milli": 5_000, "line_total_paise": 1_000}],
    }).status_code == 200
    Chat(client).send("Walk-in sold 5 packets of Maggi for 50 cash")  # left pending
    clock.set(TODAY)
    assert [m[1] for m in _movements(db, maggi["id"])] == ["opening"]  # no sale movement was written
    sales = entry(client, maggi["id"])["sales"]
    assert (sales["units_sold_milli"], sales["average_daily_sales_milli"]) == (0, 0)


def test_case_d_only_the_unreversed_sales_count(client: TestClient, clock: FakeClock) -> None:
    maggi = product_with_history(client, clock)
    rice = create_product(client, "Rice", "kg", low_stock_threshold_milli=1_000)
    opening_stock(client, rice["id"], 20_000)
    clock.set("2026-11-20T06:00:00")
    sell(client, maggi, 2_000)
    undone = sell(client, maggi, 7_000)
    sell(client, maggi, 1_000)
    both = client.post("/api/ledger/sales", json={  # one sale with two lines, reversed as a whole
        "total_paise": 2_000, "cash_paise": 2_000, "confirmed": True, "idempotency_key": new_key(),
        "lines": [
            {"product_id": maggi["id"], "quantity_milli": 4_000, "line_total_paise": 1_000},
            {"product_id": rice["id"], "quantity_milli": 3_000, "line_total_paise": 1_000},
        ],
    })
    assert both.status_code == 201, both.text
    clock.set("2026-11-22T06:00:00")
    assert post_reversal(client, undone).status_code == 201
    assert post_reversal(client, both.json()["transaction"]["id"]).status_code == 201
    clock.set(TODAY)
    m = entry(client, maggi["id"])
    # Sold 2 + 7 + 1 + 4 = 14; reversed 7 and 4; counted 3 over 10 days = 0.3 a day.
    assert (m["sales"]["units_sold_milli"], m["sales"]["average_daily_sales_milli"]) == (3_000, 300)
    assert m["stock_milli"] == 47_000
    r = entry(client, rice["id"])
    assert (r["sales"]["units_sold_milli"], r["stock_milli"]) == (0, 20_000)
