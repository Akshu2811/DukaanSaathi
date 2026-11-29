"""Small helpers for driving the API in tests. Amounts are always integer paise."""

import uuid
from typing import Any

from fastapi.testclient import TestClient


def headers(shop: int | None) -> dict[str, str]:
    return {"X-Shop-Id": str(shop)} if shop is not None else {}


def new_key() -> str:
    return uuid.uuid4().hex


def error_code(response: Any) -> str:
    return response.json()["error"]["code"]


def register(
    client: TestClient,
    first: str,
    last: str,
    mobile: str | None = None,
    *,
    shop: int | None = None,
) -> dict[str, Any]:
    response = client.post(
        "/api/customers",
        json={"first_name": first, "last_name": last, "mobile": mobile},
        headers=headers(shop),
    )
    assert response.status_code == 201, response.text
    return response.json()["customer"]


def post_sale(
    client: TestClient,
    *,
    total: int,
    cash: int,
    customer_id: int | None = None,
    note: str | None = None,
    key: str | None = None,
    shop: int | None = None,
    upi: int | None = None,
    credit: int | None = None,
) -> Any:
    body: dict[str, Any] = {
        "customer_id": customer_id,
        "total_paise": total,
        "cash_paise": cash,
        "note": note,
        "confirmed": True,
        "idempotency_key": key or new_key(),
    }
    # Left out unless given, so most tests also cover clients that predate UPI (2U).
    if upi is not None:
        body["upi_paise"] = upi
    if credit is not None:
        body["credit_paise"] = credit
    return client.post("/api/ledger/sales", json=body, headers=headers(shop))


def sale(client: TestClient, **kwargs: Any) -> dict[str, Any]:
    response = post_sale(client, **kwargs)
    assert response.status_code == 201, response.text
    return response.json()


def post_repayment(
    client: TestClient,
    *,
    customer_id: int,
    amount: int,
    key: str | None = None,
    shop: int | None = None,
    method: str | None = None,
) -> Any:
    body: dict[str, Any] = {
        "customer_id": customer_id,
        "amount_paise": amount,
        "confirmed": True,
        "idempotency_key": key or new_key(),
    }
    if method is not None:  # left out = an older client (cash)
        body["method"] = method
    return client.post("/api/ledger/repayments", json=body, headers=headers(shop))


def repay(client: TestClient, **kwargs: Any) -> dict[str, Any]:
    response = post_repayment(client, **kwargs)
    assert response.status_code == 201, response.text
    return response.json()


def post_reversal(
    client: TestClient,
    transaction_id: int,
    *,
    reason: str = "Entered by mistake",
    key: str | None = None,
    shop: int | None = None,
) -> Any:
    return client.post(
        f"/api/ledger/transactions/{transaction_id}/reversal",
        json={"reason": reason, "confirmed": True, "idempotency_key": key or new_key()},
        headers=headers(shop),
    )


def balance(client: TestClient, customer_id: int, *, shop: int | None = None) -> int:
    response = client.get(f"/api/customers/{customer_id}", headers=headers(shop))
    assert response.status_code == 200, response.text
    return response.json()["balance_paise"]


def transaction_count(client: TestClient, *, shop: int | None = None) -> int:
    return len(client.get("/api/ledger/transactions?limit=200", headers=headers(shop)).json())
