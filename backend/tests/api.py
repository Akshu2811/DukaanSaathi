"""Small helpers for driving the API in tests. Amounts are always integer paise."""

import uuid
from datetime import timedelta
from typing import Any

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select


COOKIE = "ds_session"
OWNER_PASSWORD = "test-owner-password"
# Session tokens of the shops signed in during the current test (reset by conftest per test).
TOKENS: dict[int, str] = {}


def headers(shop: int | None) -> dict[str, str]:
    """Request headers for acting as `shop`'s owner. None: the client's own session (shop 1).

    Since Round 3 Module 4 the shop comes from the session, so a shop's headers carry its owner's
    session cookie as well as X-Shop-Id. A shop with no session gets X-Shop-Id alone, which the
    API refuses unless it is the signed-in shop (403 SHOP_ACCESS_DENIED)."""
    if shop is None:
        return {}
    result = {"X-Shop-Id": str(shop)}
    if shop in TOKENS:
        result["Cookie"] = f"{COOKIE}={TOKENS[shop]}"
    return result


def owner_session(app: FastAPI, shop_id: int) -> str:
    """Creates shop `shop_id`'s test owner (if needed) and a session for it, directly in the database
    (no audit rows, so tests that count audit events are unaffected). Returns the cookie token."""
    from app.modules.auth.models import AuthSession, User
    from app.modules.auth.passwords import hash_password
    from app.modules.auth.service import token_hash

    now = app.state.clock()
    with app.state.session_factory() as db:
        user = db.scalar(select(User).where(User.username == f"owner{shop_id}"))
        if user is None:
            user = User(shop_id=shop_id, username=f"owner{shop_id}", is_active=True, created_at=now,
                        password_hash=hash_password(OWNER_PASSWORD, n=2**10))
            db.add(user)
            db.flush()
        token = uuid.uuid4().hex + uuid.uuid4().hex
        db.add(AuthSession(token_hash=token_hash(token), user_id=user.id, created_at=now,
                           expires_at=now + timedelta(days=30)))
        db.commit()
    TOKENS[shop_id] = token
    return token


def sign_in(client: TestClient, shop_id: int = 1) -> str:
    """Signs `client` in (its cookie jar) as shop `shop_id`'s owner."""
    token = owner_session(client.app, shop_id)  # type: ignore[arg-type]
    client.cookies.set(COOKIE, token, domain="testserver.local", path="/api")
    return token


def new_shop(client: TestClient, name: str = "Second Shop") -> int:
    """Creates another shop with a signed-in owner; `headers(shop)` then acts as that owner.
    (Shops are created only by scripts/manage_users.py since Module 4, so tests use the database.)"""
    from app.modules.shops.models import Shop

    app: FastAPI = client.app  # type: ignore[assignment]
    with app.state.session_factory() as db:
        shop = Shop(name=name, created_at=app.state.clock())
        db.add(shop)
        db.commit()
        shop_id = shop.id
    owner_session(app, shop_id)
    return shop_id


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
    method: str | None = "cash",
) -> Any:
    body: dict[str, Any] = {
        "customer_id": customer_id,
        "amount_paise": amount,
        "confirmed": True,
        "idempotency_key": key or new_key(),
    }
    if method is not None:  # None = leave it out, which the API refuses (QA D-01)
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


# --- Round 3 Module 1: products and stock -------------------------------------------------


def create_product(client: TestClient, name: str, unit: str = "packet", *, shop: int | None = None, **fields: Any) -> dict[str, Any]:
    response = client.post("/api/products", json={"name": name, "unit": unit, **fields}, headers=headers(shop))
    assert response.status_code == 201, response.text
    return response.json()


def post_adjustment(client: TestClient, *, shop: int | None = None, key: str | None = None, **body: Any) -> Any:
    return client.post(
        "/api/inventory/adjustments",
        json={**body, "confirmed": True, "idempotency_key": key or new_key()},
        headers=headers(shop),
    )


def opening_stock(client: TestClient, product_id: int, quantity_milli: int, *, shop: int | None = None) -> dict[str, Any]:
    response = post_adjustment(client, shop=shop, product_id=product_id, kind="opening", quantity_milli=quantity_milli)
    assert response.status_code == 201, response.text
    return response.json()


def stock(client: TestClient, product_id: int, *, shop: int | None = None) -> int | None:
    response = client.get(f"/api/products/{product_id}", headers=headers(shop))
    assert response.status_code == 200, response.text
    return response.json()["stock_milli"]


def post_purchase(client: TestClient, *, shop: int | None = None, key: str | None = None, **body: Any) -> Any:
    return client.post(
        "/api/purchases",
        json={**body, "confirmed": True, "idempotency_key": key or new_key()},
        headers=headers(shop),
    )


def purchase(client: TestClient, **kwargs: Any) -> dict[str, Any]:
    response = post_purchase(client, **kwargs)
    assert response.status_code == 201, response.text
    return response.json()["purchase"]


def post_expense(client: TestClient, *, shop: int | None = None, key: str | None = None, **body: Any) -> Any:
    return client.post(
        "/api/expenses",
        json={**body, "confirmed": True, "idempotency_key": key or new_key()},
        headers=headers(shop),
    )


def expense(client: TestClient, **kwargs: Any) -> dict[str, Any]:
    response = post_expense(client, **kwargs)
    assert response.status_code == 201, response.text
    return response.json()["expense"]


def forget_test_users(database_url: str) -> None:
    """Removes the test owners and sessions, so a test about an older migration can downgrade
    below 0011 (whose downgrade refuses while users exist). Test-only: models restoring a backup."""
    from sqlalchemy import text

    from app.core.db import create_db_engine

    engine = create_db_engine(database_url)
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM sessions"))
        conn.execute(text("DELETE FROM users"))
    engine.dispose()
