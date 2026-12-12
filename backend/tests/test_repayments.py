from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.api import (
    balance,
    error_code,
    new_key,
    post_repayment,
    register,
    repay,
    sale,
    transaction_count,
)


@pytest.fixture
def customer(client: TestClient) -> dict[str, Any]:
    c = register(client, "Lakshmi", "Devi")
    sale(client, customer_id=c["id"], total=50_000, cash=10_000)  # owes ₹400
    return c


def test_repayment_reduces_balance_as_a_separate_transaction(
    client: TestClient, customer: dict[str, Any]
) -> None:
    result = repay(client, customer_id=customer["id"], amount=15_000)
    tx = result["transaction"]
    assert tx["kind"] == "repayment"
    assert tx["repayment_paise"] == 15_000
    assert tx["balance_delta_paise"] == -15_000
    assert tx["total_paise"] == tx["cash_paise"] == tx["credit_paise"] == 0
    assert result["customer_balance_paise"] == 25_000
    assert balance(client, customer["id"]) == 25_000
    assert transaction_count(client) == 2


def test_full_repayment_clears_balance(client: TestClient, customer: dict[str, Any]) -> None:
    repay(client, customer_id=customer["id"], amount=40_000)
    assert balance(client, customer["id"]) == 0


def test_overpayment_is_rejected_with_details(client: TestClient, customer: dict[str, Any]) -> None:
    response = post_repayment(client, customer_id=customer["id"], amount=40_001)
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "REPAYMENT_EXCEEDS_BALANCE"
    assert error["details"] == {
        "balance_paise": 40_000,
        "amount_paise": 40_001,
        "excess_paise": 1,
    }
    assert balance(client, customer["id"]) == 40_000
    assert transaction_count(client) == 1


def test_overpayment_preview_is_also_rejected(client: TestClient, customer: dict[str, Any]) -> None:
    response = client.post(
        "/api/ledger/repayments/preview",
        json={"customer_id": customer["id"], "amount_paise": 50_000, "method": "cash"},
    )
    assert error_code(response) == "REPAYMENT_EXCEEDS_BALANCE"


def test_repayment_with_no_balance_is_rejected(client: TestClient) -> None:
    c = register(client, "Mahesh", "Babu")
    response = post_repayment(client, customer_id=c["id"], amount=100)
    assert response.status_code == 422
    assert error_code(response) == "NO_OUTSTANDING_BALANCE"
    assert transaction_count(client) == 0


def test_repeated_repayments_cannot_overpay_in_total(
    client: TestClient, customer: dict[str, Any]
) -> None:
    repay(client, customer_id=customer["id"], amount=30_000)
    response = post_repayment(client, customer_id=customer["id"], amount=10_001)
    assert error_code(response) == "REPAYMENT_EXCEEDS_BALANCE"
    repay(client, customer_id=customer["id"], amount=10_000)
    assert balance(client, customer["id"]) == 0


@pytest.mark.parametrize("amount", [0, -500, 10.5])
def test_repayment_amount_must_be_a_positive_integer(
    client: TestClient, customer: dict[str, Any], amount: Any
) -> None:
    response = client.post(
        "/api/ledger/repayments",
        json={
            "customer_id": customer["id"],
            "amount_paise": amount,
            "confirmed": True,
            "idempotency_key": new_key(),
        },
    )
    assert response.status_code == 422
    assert transaction_count(client) == 1


def test_repayment_requires_customer(client: TestClient) -> None:
    response = client.post(
        "/api/ledger/repayments",
        json={"amount_paise": 100, "confirmed": True, "idempotency_key": new_key()},
    )
    assert response.status_code == 422


def test_repayment_for_unknown_customer_is_404(client: TestClient) -> None:
    response = post_repayment(client, customer_id=999, amount=100)
    assert response.status_code == 404


def test_repayment_preview_shows_balance_change(
    client: TestClient, customer: dict[str, Any]
) -> None:
    response = client.post(
        "/api/ledger/repayments/preview",
        json={"customer_id": customer["id"], "amount_paise": 10_000, "method": "upi", "note": "  UPI  "},
    )
    body = response.json()
    assert body["balance_before_paise"] == 40_000
    assert body["balance_after_paise"] == 30_000
    assert body["note"] == "UPI"
    assert transaction_count(client) == 1


def test_unconfirmed_repayment_is_never_saved(client: TestClient, customer: dict[str, Any]) -> None:
    response = client.post(
        "/api/ledger/repayments",
        json={
            "customer_id": customer["id"],
            "amount_paise": 100,
            "confirmed": False,
            "idempotency_key": new_key(),
        },
    )
    assert response.status_code == 422
    assert balance(client, customer["id"]) == 40_000
