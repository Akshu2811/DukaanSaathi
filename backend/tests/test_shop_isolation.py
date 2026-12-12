"""Every customer and ledger operation is scoped to the shop in the X-Shop-Id header."""

import pytest
from fastapi.testclient import TestClient

from tests.api import (
    balance,
    error_code,
    headers,
    new_key,
    new_shop,
    post_repayment,
    post_reversal,
    post_sale,
    register,
    sale,
    transaction_count,
)


@pytest.fixture
def other_shop(client: TestClient) -> int:
    return new_shop(client, "Second Shop")


def test_default_shop_exists(client: TestClient) -> None:
    assert client.get("/api/shops").json()[0]["id"] == 1


def test_customers_are_invisible_across_shops(client: TestClient, other_shop: int) -> None:
    mine = register(client, "Ramesh", "Kumar")
    h = headers(other_shop)
    assert client.get("/api/customers", headers=h).json() == []
    assert client.get(f"/api/customers/{mine['id']}", headers=h).status_code == 404
    assert client.get(f"/api/customers/{mine['id']}/ledger", headers=h).status_code == 404
    found = client.post("/api/customers/identify", json={"first_name": "Ramesh"}, headers=h)
    assert found.json()["status"] == "not_found"


def test_same_name_and_mobile_allowed_in_different_shops(
    client: TestClient, other_shop: int
) -> None:

    register(client, "Ramesh", "Kumar", "9876543210")
    theirs = register(client, "Ramesh", "Kumar", "9876543210", shop=other_shop)
    assert theirs["mobile"] == "9876543210"
    # A duplicate name only requires a mobile within the same shop.
    register(client, "Suresh", "Rao")
    register(client, "Suresh", "Rao", shop=other_shop)


def test_cannot_record_against_another_shops_customer(client: TestClient, other_shop: int) -> None:
    mine = register(client, "Ramesh", "Kumar")
    sale(client, customer_id=mine["id"], total=10_000, cash=0)

    response = post_sale(client, customer_id=mine["id"], total=1_000, cash=0, shop=other_shop)
    assert response.status_code == 404
    assert error_code(response) == "CUSTOMER_NOT_FOUND"
    response = post_repayment(client, customer_id=mine["id"], amount=1_000, shop=other_shop)
    assert response.status_code == 404
    assert balance(client, mine["id"]) == 10_000


def test_transactions_and_reports_are_per_shop(client: TestClient, other_shop: int) -> None:
    mine = sale(client, total=5_000, cash=5_000)["transaction"]
    sale(client, total=7_000, cash=7_000, shop=other_shop)

    assert transaction_count(client) == 1
    assert transaction_count(client, shop=other_shop) == 1
    h = headers(other_shop)
    assert client.get(f"/api/ledger/transactions/{mine['id']}", headers=h).status_code == 404
    assert post_reversal(client, mine["id"], shop=other_shop).status_code == 404

    report = client.get("/api/reports/daily?date=2026-11-28", headers=h).json()
    assert report["total_sales_paise"] == 7_000


def test_idempotency_keys_are_scoped_per_shop(client: TestClient, other_shop: int) -> None:
    key = new_key()
    assert post_sale(client, total=1_000, cash=1_000, key=key).status_code == 201
    assert post_sale(client, total=1_000, cash=1_000, key=key, shop=other_shop).status_code == 201


def test_unknown_shop_is_rejected(client: TestClient) -> None:
    # Since Round 3 Module 4 the session decides the shop: naming any other shop, existing or
    # not, is refused before anything is looked up (previously 404 SHOP_NOT_FOUND).
    response = client.get("/api/customers", headers=headers(42))
    assert response.status_code == 403
    assert error_code(response) == "SHOP_ACCESS_DENIED"
