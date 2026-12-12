"""Milestone 2U: UPI in sales and repayments, reversals, and the daily summary.

UPI is a payment method the shopkeeper declares. Nothing here is verified with a bank."""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.api import (
    balance,
    error_code,
    new_key,
    post_repayment,
    post_reversal,
    post_sale,
    register,
    repay,
    sale,
)


def daily(client: TestClient) -> dict[str, Any]:
    return client.get("/api/reports/daily", params={"date": "2026-11-28"}).json()


@pytest.fixture
def ramesh(client: TestClient) -> dict[str, Any]:
    return register(client, "Ramesh", "Kumar")


# --- Sales ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("cash", "upi", "credit"),
    [
        (1000, 0, 0),  # cash only
        (0, 1000, 0),  # UPI only
        (0, 0, 1000),  # credit only
        (400, 600, 0),  # cash + UPI
        (400, 0, 600),  # cash + credit
        (0, 400, 600),  # UPI + credit
        (300, 400, 300),  # cash + UPI + credit
    ],
)
def test_sale_combinations(client: TestClient, ramesh: dict, cash: int, upi: int, credit: int) -> None:
    body = sale(client, customer_id=ramesh["id"], total=1000, cash=cash, upi=upi)
    tx = body["transaction"]
    assert (tx["total_paise"], tx["cash_paise"], tx["upi_paise"], tx["credit_paise"]) == (1000, cash, upi, credit)
    assert tx["repayment_method"] is None
    assert body["customer_balance_paise"] == credit
    assert balance(client, ramesh["id"]) == credit


def test_sale_preview_shows_upi_and_saves_nothing(client: TestClient, ramesh: dict) -> None:
    preview = client.post(
        "/api/ledger/sales/preview",
        json={"customer_id": ramesh["id"], "total_paise": 1000, "cash_paise": 300, "upi_paise": 400},
    ).json()
    assert (preview["cash_paise"], preview["upi_paise"], preview["credit_paise"]) == (300, 400, 300)
    assert client.get("/api/ledger/transactions").json() == []


def test_walk_in_upi_sale_needs_no_customer(client: TestClient) -> None:
    tx = sale(client, total=1000, cash=0, upi=1000)["transaction"]
    assert tx["customer"] is None and tx["upi_paise"] == 1000


def test_walk_in_sale_with_credit_still_needs_a_customer(client: TestClient) -> None:
    response = post_sale(client, total=1000, cash=200, upi=300)
    assert error_code(response) == "CREDIT_REQUIRES_CUSTOMER"


@pytest.mark.parametrize(
    ("cash", "upi", "credit", "code"),
    [
        (600, 500, None, "PAID_EXCEEDS_TOTAL"),
        (0, 1200, None, "UPI_EXCEEDS_TOTAL"),
        (1200, 0, None, "CASH_EXCEEDS_TOTAL"),
        (300, 400, 200, "CREDIT_MISMATCH"),  # 300 + 400 + 200 != 1000
    ],
)
def test_invalid_breakdowns_are_rejected(
    client: TestClient, ramesh: dict, cash: int, upi: int, credit: int | None, code: str
) -> None:
    response = post_sale(client, customer_id=ramesh["id"], total=1000, cash=cash, upi=upi, credit=credit)
    assert error_code(response) == code
    assert client.get("/api/ledger/transactions").json() == []


def test_explicit_matching_credit_is_accepted(client: TestClient, ramesh: dict) -> None:
    tx = sale(client, customer_id=ramesh["id"], total=1000, cash=300, upi=400, credit=300)["transaction"]
    assert tx["credit_paise"] == 300


@pytest.mark.parametrize("upi", [-1, 1.5, "100", True])
def test_upi_must_be_a_non_negative_integer(client: TestClient, ramesh: dict, upi: Any) -> None:
    response = client.post(
        "/api/ledger/sales",
        json={"customer_id": ramesh["id"], "total_paise": 1000, "cash_paise": 0, "upi_paise": upi,
              "confirmed": True, "idempotency_key": new_key()},
    )
    assert response.status_code == 422


def test_sale_idempotency_includes_upi(client: TestClient, ramesh: dict) -> None:
    key = new_key()
    first = post_sale(client, customer_id=ramesh["id"], total=1000, cash=0, upi=400, key=key)
    again = post_sale(client, customer_id=ramesh["id"], total=1000, cash=0, upi=400, key=key)
    assert first.status_code == 201 and again.status_code == 200
    assert again.json()["replayed"] is True
    assert again.json()["transaction"]["id"] == first.json()["transaction"]["id"]
    different = post_sale(client, customer_id=ramesh["id"], total=1000, cash=0, upi=500, key=key)
    assert error_code(different) == "IDEMPOTENCY_KEY_REUSED"
    assert len(client.get("/api/ledger/transactions").json()) == 1


# --- Repayments -------------------------------------------------------------------------


@pytest.mark.parametrize("method", ["cash", "upi"])
def test_repayment_methods(client: TestClient, ramesh: dict, method: str) -> None:
    sale(client, customer_id=ramesh["id"], total=1000, cash=0)
    body = repay(client, customer_id=ramesh["id"], amount=400, method=method)
    assert body["transaction"]["repayment_method"] == method
    assert body["transaction"]["repayment_paise"] == 400
    assert body["transaction"]["upi_paise"] == 0  # the amount is repayment_paise; the method says how
    assert balance(client, ramesh["id"]) == 600


def test_repayment_without_method_is_refused_not_saved_as_cash(client: TestClient, ramesh: dict) -> None:
    """QA D-01 (Day 2): the method is never assumed. Preview and save both refuse a missing one."""
    sale(client, customer_id=ramesh["id"], total=1000, cash=0)
    preview = client.post("/api/ledger/repayments/preview", json={"customer_id": ramesh["id"], "amount_paise": 400})
    assert preview.status_code == 422
    assert preview.json()["error"]["details"]["errors"][0]["loc"] == ["body", "method"]
    saved = post_repayment(client, customer_id=ramesh["id"], amount=400, method=None)
    assert saved.status_code == 422
    assert saved.json()["error"]["details"]["errors"][0]["loc"] == ["body", "method"]
    assert balance(client, ramesh["id"]) == 1000
    assert [t["kind"] for t in client.get("/api/ledger/transactions").json()] == ["sale"]


@pytest.mark.parametrize("method", ["cash", "upi"])
def test_an_explicit_method_is_saved_exactly_as_given(client: TestClient, ramesh: dict, method: str) -> None:
    sale(client, customer_id=ramesh["id"], total=1000, cash=0)
    preview = client.post(
        "/api/ledger/repayments/preview",
        json={"customer_id": ramesh["id"], "amount_paise": 400, "method": method},
    )
    assert preview.status_code == 200 and preview.json()["method"] == method
    assert repay(client, customer_id=ramesh["id"], amount=400, method=method)["transaction"]["repayment_method"] == method


@pytest.mark.parametrize("method", ["card", "UPI", "Cash", "", None, 1])
def test_an_invalid_method_is_refused_by_the_preview_too(client: TestClient, ramesh: dict, method: Any) -> None:
    sale(client, customer_id=ramesh["id"], total=1000, cash=0)
    response = client.post(
        "/api/ledger/repayments/preview",
        json={"customer_id": ramesh["id"], "amount_paise": 400, "method": method},
    )
    assert response.status_code == 422


def test_the_service_has_no_cash_default() -> None:
    """Callers inside the backend (the chat's confirm) must pass the method; there is no fallback."""
    import inspect

    from app.modules.ledger import service as ledger_service

    for fn in (ledger_service.plan_repayment, ledger_service.record_repayment):
        assert inspect.signature(fn).parameters["method"].default is inspect.Parameter.empty


def test_repayment_preview_shows_method(client: TestClient, ramesh: dict) -> None:
    sale(client, customer_id=ramesh["id"], total=1000, cash=0)
    preview = client.post(
        "/api/ledger/repayments/preview", json={"customer_id": ramesh["id"], "amount_paise": 400, "method": "upi"}
    ).json()
    assert preview["method"] == "upi" and preview["balance_after_paise"] == 600


@pytest.mark.parametrize("method", ["card", "UPI", "", None])
def test_unknown_method_is_rejected(client: TestClient, ramesh: dict, method: Any) -> None:
    sale(client, customer_id=ramesh["id"], total=1000, cash=0)
    response = client.post(
        "/api/ledger/repayments",
        json={"customer_id": ramesh["id"], "amount_paise": 100, "method": method, "confirmed": True,
              "idempotency_key": new_key()},
    )
    assert response.status_code == 422


def test_upi_repayment_cannot_exceed_balance(client: TestClient, ramesh: dict) -> None:
    sale(client, customer_id=ramesh["id"], total=1000, cash=0)
    response = post_repayment(client, customer_id=ramesh["id"], amount=1500, method="upi")
    assert error_code(response) == "REPAYMENT_EXCEEDS_BALANCE"
    assert balance(client, ramesh["id"]) == 1000


def test_repayment_idempotency_includes_method(client: TestClient, ramesh: dict) -> None:
    sale(client, customer_id=ramesh["id"], total=1000, cash=0)
    key = new_key()
    assert post_repayment(client, customer_id=ramesh["id"], amount=400, method="upi", key=key).status_code == 201
    assert post_repayment(client, customer_id=ramesh["id"], amount=400, method="upi", key=key).status_code == 200
    reused = post_repayment(client, customer_id=ramesh["id"], amount=400, method="cash", key=key)
    assert error_code(reused) == "IDEMPOTENCY_KEY_REUSED"
    assert balance(client, ramesh["id"]) == 600


# --- Reversals --------------------------------------------------------------------------


def test_reversing_a_mixed_sale_negates_every_part(client: TestClient, ramesh: dict) -> None:
    original = sale(client, customer_id=ramesh["id"], total=1000, cash=300, upi=400)["transaction"]
    reversal = post_reversal(client, original["id"]).json()["transaction"]
    assert (reversal["total_paise"], reversal["cash_paise"], reversal["upi_paise"], reversal["credit_paise"]) == (
        -1000, -300, -400, -300,
    )
    assert reversal["repayment_method"] is None
    assert balance(client, ramesh["id"]) == 0
    report = daily(client)
    assert report["net_sales_paise"] == 0
    assert (report["cash_collected_paise"], report["upi_collected_paise"], report["total_collected_paise"]) == (0, 0, 0)
    assert report["reversed_upi_sales_paise"] == 400


@pytest.mark.parametrize("method", ["cash", "upi"])
def test_reversing_a_repayment_keeps_its_method(client: TestClient, ramesh: dict, method: str) -> None:
    sale(client, customer_id=ramesh["id"], total=1000, cash=0)
    repayment = repay(client, customer_id=ramesh["id"], amount=400, method=method)["transaction"]
    reversal = post_reversal(client, repayment["id"]).json()["transaction"]
    assert reversal["repayment_method"] == method
    assert reversal["repayment_paise"] == -400
    assert balance(client, ramesh["id"]) == 1000
    report = daily(client)
    assert report[f"net_{method}_repayments_paise"] == 0
    assert report[f"reversed_{method}_repayments_paise"] == 400
    assert report["total_collected_paise"] == 0


# --- Daily summary ----------------------------------------------------------------------


def test_summary_separates_cash_and_upi(client: TestClient, ramesh: dict) -> None:
    lakshmi = register(client, "Lakshmi", "Devi")
    sale(client, total=500, cash=500)  # walk-in cash
    sale(client, total=700, cash=0, upi=700)  # walk-in UPI
    sale(client, customer_id=ramesh["id"], total=1000, cash=300, upi=400)  # + 300 credit
    sale(client, customer_id=lakshmi["id"], total=900, cash=0)  # all credit
    repay(client, customer_id=ramesh["id"], amount=100, method="cash")
    repay(client, customer_id=lakshmi["id"], amount=250, method="upi")

    report = daily(client)
    assert report["total_sales_paise"] == 3100
    assert report["cash_sales_paise"] == 800
    assert report["upi_sales_paise"] == 1100
    assert report["credit_given_paise"] == 1200
    assert report["cash_sales_paise"] + report["upi_sales_paise"] + report["credit_given_paise"] == 3100
    assert report["repayments_paise"] == 350
    assert (report["cash_repayments_paise"], report["upi_repayments_paise"]) == (100, 250)
    assert report["cash_collected_paise"] == 900  # 800 cash sales + 100 cash repayment
    assert report["upi_collected_paise"] == 1350  # 1100 UPI sales + 250 UPI repayment
    assert report["total_collected_paise"] == 2250  # credit (udhaar) is never collected money
    assert report["current_outstanding_paise"] == 1200 - 350


def test_older_clients_still_get_their_fields(client: TestClient, ramesh: dict) -> None:
    """Fields that existed before 2U keep their names and meanings for cash-only data."""
    sale(client, customer_id=ramesh["id"], total=1000, cash=400)
    repay(client, customer_id=ramesh["id"], amount=100)
    report = daily(client)
    assert report["cash_sales_paise"] == 400
    assert report["repayments_paise"] == report["net_repayments_paise"] == 100
    assert report["cash_collected_paise"] == 500
