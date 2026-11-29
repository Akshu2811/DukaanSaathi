from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.api import balance, error_code, new_key, post_sale, register, sale, transaction_count
from tests.conftest import FakeClock


@pytest.fixture
def customer(client: TestClient) -> dict[str, Any]:
    return register(client, "Ramesh", "Kumar")


def test_cash_only_sale(client: TestClient, customer: dict[str, Any]) -> None:
    result = sale(client, customer_id=customer["id"], total=25_000, cash=25_000, note="Rice 5kg")
    tx = result["transaction"]
    assert tx["kind"] == "sale"
    assert (tx["total_paise"], tx["cash_paise"], tx["credit_paise"]) == (25_000, 25_000, 0)
    assert tx["balance_delta_paise"] == 0
    assert tx["note"] == "Rice 5kg"
    assert tx["customer"]["id"] == customer["id"]
    assert result["customer_balance_paise"] == 0
    assert result["replayed"] is False


def test_walk_in_cash_sale_without_customer(client: TestClient) -> None:
    tx = sale(client, total=4_000, cash=4_000)["transaction"]
    assert tx["customer"] is None
    assert tx["credit_paise"] == 0


def test_walk_in_sale_on_credit_is_rejected(client: TestClient) -> None:
    response = post_sale(client, total=4_000, cash=1_000)
    assert response.status_code == 422
    assert error_code(response) == "CREDIT_REQUIRES_CUSTOMER"
    assert transaction_count(client) == 0


def test_full_credit_sale(client: TestClient, customer: dict[str, Any]) -> None:
    result = sale(client, customer_id=customer["id"], total=30_000, cash=0)
    assert result["transaction"]["credit_paise"] == 30_000
    assert result["customer_balance_paise"] == 30_000
    assert balance(client, customer["id"]) == 30_000


def test_partial_cash_and_credit_sale(client: TestClient, customer: dict[str, Any]) -> None:
    tx = sale(client, customer_id=customer["id"], total=50_050, cash=20_000)["transaction"]
    assert tx["credit_paise"] == 30_050  # credit = total - cash, exactly, in paise
    assert tx["cash_paise"] + tx["credit_paise"] == tx["total_paise"]
    assert balance(client, customer["id"]) == 30_050


def test_cash_cannot_exceed_total(client: TestClient, customer: dict[str, Any]) -> None:
    response = post_sale(client, customer_id=customer["id"], total=10_000, cash=10_001)
    assert response.status_code == 422
    assert error_code(response) == "CASH_EXCEEDS_TOTAL"
    assert transaction_count(client) == 0


def test_zero_total_rejected(client: TestClient) -> None:
    response = post_sale(client, total=0, cash=0)
    assert error_code(response) == "SALE_TOTAL_NOT_POSITIVE"


@pytest.mark.parametrize(
    "amounts",
    [
        {"total_paise": -100, "cash_paise": 0},
        {"total_paise": 100, "cash_paise": -1},
        {"total_paise": 100.5, "cash_paise": 0},  # floats are never accepted
        {"total_paise": 100.0, "cash_paise": 0},
        {"total_paise": "100", "cash_paise": 0},
        {"total_paise": True, "cash_paise": 0},
        {"total_paise": 1_000_000_001, "cash_paise": 0},  # above the per-transaction cap
    ],
)
def test_invalid_amounts_rejected(client: TestClient, amounts: dict[str, Any]) -> None:
    response = client.post(
        "/api/ledger/sales",
        json={**amounts, "confirmed": True, "idempotency_key": new_key()},
    )
    assert response.status_code == 422
    assert transaction_count(client) == 0


def test_credit_cross_check_must_match(client: TestClient, customer: dict[str, Any]) -> None:
    response = client.post(
        "/api/ledger/sales/preview",
        json={
            "customer_id": customer["id"],
            "total_paise": 10_000,
            "cash_paise": 4_000,
            "credit_paise": 5_000,
        },
    )
    assert error_code(response) == "CREDIT_MISMATCH"
    assert response.json()["error"]["details"]["expected_credit_paise"] == 6_000


def test_preview_saves_nothing_and_shows_balance_change(
    client: TestClient, customer: dict[str, Any]
) -> None:
    sale(client, customer_id=customer["id"], total=10_000, cash=0)
    response = client.post(
        "/api/ledger/sales/preview",
        json={"customer_id": customer["id"], "total_paise": 7_500, "cash_paise": 2_500},
    )
    assert response.status_code == 200
    assert response.json() == {
        "customer": {
            "id": customer["id"],
            "code": customer["code"],
            "full_name": "Ramesh Kumar",
            "mobile": None,
        },
        "total_paise": 7_500,
        "cash_paise": 2_500,
        "upi_paise": 0,  # an older client that sends no UPI amount (2U)
        "credit_paise": 5_000,
        "note": None,
        "balance_before_paise": 10_000,
        "balance_after_paise": 15_000,
    }
    assert transaction_count(client) == 1
    assert balance(client, customer["id"]) == 10_000


@pytest.mark.parametrize(
    "confirmation",
    [
        {"confirmed": False, "idempotency_key": "abcdefgh12"},
        {"idempotency_key": "abcdefgh12"},
        {"confirmed": True},
        {"confirmed": "true", "idempotency_key": "abcdefgh12"},
        {"confirmed": 1, "idempotency_key": "abcdefgh12"},
    ],
)
def test_unconfirmed_sale_is_never_saved(
    client: TestClient, customer: dict[str, Any], confirmation: dict[str, Any]
) -> None:
    response = client.post(
        "/api/ledger/sales",
        json={"customer_id": customer["id"], "total_paise": 1_000, "cash_paise": 0, **confirmation},
    )
    assert response.status_code == 422
    assert transaction_count(client) == 0


def test_retry_with_same_key_does_not_double_save(
    client: TestClient, customer: dict[str, Any]
) -> None:
    key = new_key()
    first = post_sale(client, customer_id=customer["id"], total=10_000, cash=0, key=key)
    retry = post_sale(client, customer_id=customer["id"], total=10_000, cash=0, key=key)
    assert first.status_code == 201
    assert retry.status_code == 200
    assert retry.json()["replayed"] is True
    assert retry.json()["transaction"]["id"] == first.json()["transaction"]["id"]
    assert transaction_count(client) == 1
    assert balance(client, customer["id"]) == 10_000


def test_reusing_key_for_different_sale_is_rejected(
    client: TestClient, customer: dict[str, Any]
) -> None:
    key = new_key()
    post_sale(client, customer_id=customer["id"], total=10_000, cash=0, key=key)
    response = post_sale(client, customer_id=customer["id"], total=20_000, cash=0, key=key)
    assert response.status_code == 409
    assert error_code(response) == "IDEMPOTENCY_KEY_REUSED"
    assert transaction_count(client) == 1


def test_sale_for_unknown_customer_is_404(client: TestClient) -> None:
    response = post_sale(client, customer_id=999, total=1_000, cash=1_000)
    assert response.status_code == 404
    assert error_code(response) == "CUSTOMER_NOT_FOUND"


def test_sale_timestamp_comes_from_server_clock(
    client: TestClient, customer: dict[str, Any], clock: FakeClock
) -> None:
    clock.set("2026-11-28T12:34:56")
    tx = sale(client, customer_id=customer["id"], total=1_000, cash=1_000)["transaction"]
    assert tx["occurred_at"].startswith("2026-11-28T12:34:56")
