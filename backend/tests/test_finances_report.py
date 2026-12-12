"""Round 3 Module 3: GET /api/reports/finances. Money in agrees with the Round 2 daily summary;
expenses and supplier payments are reported separately by method; reversals net out; balances
both ways; ranges; shop scoping; read-only; and the wording never claims cash in hand or profit."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.api import create_product, error_code, expense, headers, new_key, post_reversal, purchase, register, repay, sale
from tests.assistant_helpers import business_snapshot as snapshot
from tests.conftest import FakeClock
from tests.api import new_shop


def finances(client: TestClient, **params: str) -> dict[str, Any]:
    r = client.get("/api/reports/finances", params=params)
    assert r.status_code == 200, r.text
    return r.json()


def line(product: dict, total: int) -> list[dict]:
    return [{"product_id": product["id"], "quantity_milli": 1_000, "line_total_paise": total}]


def test_an_empty_day_is_all_zero_and_lists_every_category(client: TestClient) -> None:
    body = finances(client)
    assert (body["from"], body["to"], body["timezone"]) == ("2026-11-28", "2026-11-28", "Asia/Kolkata")
    assert body["expenses_by_category"] == {
        c: 0 for c in ("rent", "electricity", "salary", "transport", "maintenance", "supplies", "other")
    }
    assert all(v == 0 for k, v in body.items() if k.endswith("_paise") or k.endswith("_count"))


def test_money_in_and_out_by_method_with_balances(client: TestClient) -> None:
    ramesh = register(client, "Ramesh", "Kumar")
    rice = create_product(client, "Rice", "kg")
    sale(client, total=10_000, cash=10_000)
    sale(client, customer_id=ramesh["id"], total=50_000, cash=0, upi=20_000)  # 30,000 on credit
    repay(client, customer_id=ramesh["id"], amount=5_000, method="cash")
    expense(client, category="rent", amount_paise=4_000, paid_method="cash")
    expense(client, category="electricity", amount_paise=1_500, paid_method="upi")
    purchase(client, lines=line(rice, 9_000), paid_paise=6_000, paid_method="cash", supplier_name="Sharma")
    purchase(client, lines=line(rice, 2_000), paid_paise=2_000, paid_method="upi")

    body = finances(client)
    daily = client.get("/api/reports/daily").json()
    # Money in agrees with the Round 2 daily summary.
    for k in ("cash_collected_paise", "upi_collected_paise", "total_collected_paise"):
        assert body[k] == daily[k]
    assert (body["cash_collected_paise"], body["upi_collected_paise"]) == (15_000, 20_000)
    assert body["credit_given_paise"] == 30_000  # not money collected
    assert (body["cash_expenses_paise"], body["upi_expenses_paise"], body["total_expenses_paise"]) == (4_000, 1_500, 5_500)
    assert body["expense_count"] == 2
    assert body["expenses_by_category"]["rent"] == 4_000 and body["expenses_by_category"]["electricity"] == 1_500
    assert (body["cash_paid_to_suppliers_paise"], body["upi_paid_to_suppliers_paise"]) == (6_000, 2_000)
    assert (body["purchases_total_paise"], body["purchases_unpaid_paise"], body["purchase_count"]) == (11_000, 3_000, 2)
    assert body["net_cash_movement_paise"] == 15_000 - 4_000 - 6_000
    assert body["net_upi_movement_paise"] == 20_000 - 1_500 - 2_000
    assert body["net_total_movement_paise"] == 5_000 + 16_500
    assert (body["customers_owe_paise"], body["customers_with_outstanding"]) == (25_000, 1)
    assert body["owed_to_suppliers_paise"] == 3_000


def test_reversals_net_out_and_movement_can_be_negative(client: TestClient) -> None:
    rice = create_product(client, "Rice", "kg")
    s = sale(client, total=10_000, cash=10_000)
    e = expense(client, category="salary", amount_paise=7_000, paid_method="cash")
    expense(client, category="rent", amount_paise=12_000, paid_method="cash")
    p = purchase(client, lines=line(rice, 3_000), paid_paise=0)
    assert post_reversal(client, s["transaction"]["id"]).status_code == 201
    r = client.post(f"/api/expenses/{e['id']}/reversal", json={"reason": "twice", "confirmed": True, "idempotency_key": new_key()})
    assert r.status_code == 201
    r = client.post(f"/api/purchases/{p['id']}/reversal", json={"reason": "wrong", "confirmed": True, "idempotency_key": new_key()})
    assert r.status_code == 201, r.text
    body = finances(client)
    assert body["cash_collected_paise"] == 0
    assert (body["total_expenses_paise"], body["expense_count"], body["expenses_by_category"]["salary"]) == (12_000, 1, 0)
    assert (body["purchases_total_paise"], body["purchase_count"], body["owed_to_suppliers_paise"]) == (0, 0, 0)
    assert body["net_cash_movement_paise"] == -12_000  # more recorded going out than coming in


def test_ranges_and_dates(client: TestClient, clock: FakeClock) -> None:
    expense(client, category="rent", amount_paise=1_000, paid_method="cash", spent_on="2026-11-01")  # back-dated
    sale(client, total=2_000, cash=2_000)  # 28 Nov
    clock.set("2026-11-29T06:00:00")
    expense(client, category="other", amount_paise=300, paid_method="upi")
    assert finances(client)["total_expenses_paise"] == 300  # default: today only
    assert finances(client, **{"from": "2026-11-01", "to": "2026-11-01"})["total_expenses_paise"] == 1_000
    month = finances(client, **{"from": "2026-11-01", "to": "2026-11-30"})
    assert (month["total_expenses_paise"], month["cash_collected_paise"]) == (1_300, 2_000)
    assert finances(client, to="2026-11-28")["from"] == "2026-11-28"  # only "to": that one day
    # A sale at 23:30 IST on 28 Nov is 18:00 UTC: it counts on 28 Nov (business timezone).
    clock.set("2026-11-28T18:00:00")
    sale(client, total=500, cash=500)
    assert finances(client, **{"from": "2026-11-28", "to": "2026-11-28"})["cash_collected_paise"] == 2_500


@pytest.mark.parametrize(
    ("params", "code"),
    [({"from": "2026-11-28", "to": "2026-11-27"}, "REPORT_RANGE_INVALID"),
     ({"from": "2025-11-01", "to": "2026-11-28"}, "REPORT_RANGE_TOO_LONG")],
)  # fmt: skip
def test_invalid_ranges(client: TestClient, params: dict, code: str) -> None:
    r = client.get("/api/reports/finances", params=params)
    assert (r.status_code, error_code(r)) == (422, code)


def test_another_shop_sees_only_its_own_figures(client: TestClient) -> None:
    other = new_shop(client, "Second Shop")
    expense(client, category="rent", amount_paise=1_000, paid_method="cash")
    sale(client, total=2_000, cash=2_000)
    body = client.get("/api/reports/finances", headers=headers(other)).json()
    assert body["total_expenses_paise"] == 0 and body["cash_collected_paise"] == 0


def test_the_report_writes_nothing(client: TestClient, db: Session) -> None:
    expense(client, category="rent", amount_paise=1_000, paid_method="cash")
    before = snapshot(db)
    finances(client)
    assert snapshot(db) == before


def test_the_report_never_claims_cash_in_hand_or_profit(client: TestClient) -> None:
    schema = client.get("/openapi.json").json()["components"]["schemas"]["FinancesOut"]
    text = str(schema).lower()
    assert "profit" not in [k for k in schema["properties"]]
    assert "cash_in_hand" not in text
    assert "not cash in hand" in text
