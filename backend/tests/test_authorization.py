"""Round 3, Module 4: authorization across EVERY route, shop isolation by id, spoofed X-Shop-Id,
revoked and expired sessions, the Origin check on writes, and the locked-down shop endpoints.

Routes are enumerated from the app's OpenAPI schema, so a new route that forgets authentication
fails these tests instead of being silently open.
"""

import re
import threading
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.modules.auth.dependencies import COOKIE_NAME
from tests.api import (
    OWNER_PASSWORD,
    TOKENS,
    create_product,
    error_code,
    expense,
    headers,
    new_shop,
    opening_stock,
    purchase,
    register,
    sale,
)
from tests.assistant_helpers import Chat, business_snapshot
from tests.conftest import FakeClock

# The only routes that work without a session.
OPEN = {
    ("GET", "/api/health"),
    ("GET", "/api/capabilities"),
    ("POST", "/api/auth/login"),
    ("POST", "/api/auth/logout"),
    # Sign-up: creates a new shop and its owner; limited per hour, and can be turned off (test_signup.py).
    ("POST", "/api/auth/register"),
}


def routes(app: FastAPI) -> list[tuple[str, str]]:
    return [(method.upper(), path) for path, ops in app.openapi()["paths"].items() for method in ops]


def call(client: TestClient, method: str, path: str, ids: int = 1, **kwargs: Any) -> Any:
    url = re.sub(r"\{[a-z_]+\}", str(ids), path)
    if method in ("POST", "PATCH", "PUT"):
        kwargs.setdefault("json", {})
    return client.request(method, url, **kwargs)


def test_the_route_list_is_complete(app: FastAPI) -> None:
    found = routes(app)
    assert len(found) == 69  # update when adding a route, after adding it to the checks below
    assert OPEN <= set(found)
    assert ("GET", "/api/memory") in found  # Day 2, Shop-specific Memory: protected, no id
    assert ("GET", "/api/business-performance/monthly") in found  # Monthly Profit & Loss: protected, no id


def test_every_protected_route_needs_a_session(app: FastAPI, anonymous_client: TestClient) -> None:
    protected = [r for r in routes(app) if r not in OPEN]
    assert len(protected) == 64
    for method, path in protected:
        response = call(anonymous_client, method, path)
        assert response.status_code == 401, (method, path, response.status_code, response.text)
        assert error_code(response) == "NOT_AUTHENTICATED", (method, path)


@pytest.mark.parametrize("token", ["", "x", "not-a-session-token-at-all", "a" * 43])
def test_a_forged_cookie_is_refused_everywhere(app: FastAPI, anonymous_client: TestClient, token: str) -> None:
    for method, path in [r for r in routes(app) if r not in OPEN]:
        response = call(anonymous_client, method, path, headers={"Cookie": f"{COOKIE_NAME}={token}"})
        assert response.status_code == 401, (method, path)


def test_revoked_and_expired_sessions_are_refused_everywhere(
    app: FastAPI, anonymous_client: TestClient, clock: FakeClock
) -> None:
    login = anonymous_client.post("/api/auth/login", json={"username": "owner1", "password": OWNER_PASSWORD})
    assert login.status_code == 401  # no owner yet: the test owner is created below
    from tests.api import owner_session

    owner_session(app, 1)
    login = anonymous_client.post("/api/auth/login", json={"username": "owner1", "password": OWNER_PASSWORD})
    assert login.status_code == 200
    token = anonymous_client.cookies[COOKIE_NAME]
    protected = [r for r in routes(app) if r not in OPEN]
    assert len(protected) == 64
    assert anonymous_client.get("/api/customers").status_code == 200
    # Expired: 12 hours after login, EVERY protected route refuses the session.
    clock.set("2026-11-28T18:00:00")
    for method, path in protected:
        response = call(anonymous_client, method, path)
        assert response.status_code == 401, ("expired", method, path, response.status_code)
        assert error_code(response) == "NOT_AUTHENTICATED"
    clock.set("2026-11-28T06:30:00")  # back inside the 12 hours: the same session works again
    assert anonymous_client.get("/api/customers").status_code == 200
    # Revoked by logout: EVERY protected route refuses a copy of the old cookie.
    anonymous_client.post("/api/auth/logout")
    for method, path in protected:
        response = call(anonymous_client, method, path, headers={"Cookie": f"{COOKIE_NAME}={token}"})
        assert response.status_code == 401, ("revoked", method, path)


def test_naming_another_shop_in_x_shop_id_is_refused_everywhere(app: FastAPI, client: TestClient) -> None:
    other = new_shop(client)
    spoof = {"X-Shop-Id": str(other)}  # shop 1's session, claiming shop 2
    for method, path in [r for r in routes(app) if r not in OPEN and not r[1].startswith("/api/auth")]:
        response = call(client, method, path, headers=spoof)
        assert response.status_code == 403, (method, path, response.status_code)
        assert error_code(response) == "SHOP_ACCESS_DENIED"
    # The session's own shop in the header is fine, exactly as before Module 4.
    assert client.get("/api/customers", headers={"X-Shop-Id": "1"}).status_code == 200


# --- Shop isolation by id: shop 2 cannot read, change, reverse or confirm shop 1's records ------


@pytest.fixture
def shop_one_records(client: TestClient) -> dict[str, Any]:
    """Every kind of record, id 1 each, in shop 1."""
    ramesh = register(client, "Ramesh", "Kumar", "9876543210")
    client.post(f"/api/customers/{ramesh['id']}/aliases", json={"name_part": "first", "alias": "रमेश", "confirmed": True})
    sale(client, customer_id=ramesh["id"], total=50_000, cash=0)
    rice = create_product(client, "Rice", "kg")
    client.post(f"/api/products/{rice['id']}/aliases", json={"alias": "chawal", "confirmed": True})
    opening_stock(client, rice["id"], 20_000)
    purchase(client, lines=[{"product_id": rice["id"], "quantity_milli": 10_000, "line_total_paise": 40_000}],
             paid_paise=40_000, paid_method="cash")
    expense(client, category="rent", amount_paise=800_000, paid_method="cash")
    Chat(client).send("cash sale of 120")  # pending action 1
    chat = Chat(client)
    chat.send("I bought 10 kg rice from Sharma Traders for 400")
    chat.send("200")
    chat.send("cash")  # pending purchase 1
    Chat(client).send("rent expense 8000 cash")  # pending expense 1
    return {"ramesh": ramesh, "rice": rice}


WRITE_BODIES: dict[str, dict[str, Any]] = {
    "/api/customers/{customer_id}": {"mobile": "9000000000"},
    "/api/customers/{customer_id}/aliases": {"name_part": "last", "alias": "कुमार", "confirmed": True},
    "/api/products/{product_id}": {"name": "Stolen"},
    "/api/products/{product_id}/aliases": {"alias": "dhaan", "confirmed": True},
    "/api/assistant/conversations/{conversation_id}/messages": {"text": "yes"},
}


def _body(path: str) -> dict[str, Any]:
    if path in WRITE_BODIES:
        return WRITE_BODIES[path]
    if path.endswith("/reversal/preview"):
        return {"reason": "test"}
    if path.endswith("/reversal"):
        return {"reason": "test", "confirmed": True, "idempotency_key": "cross-shop-key"}
    return {}


def test_another_shop_cannot_reach_any_record_by_id(
    app: FastAPI, client: TestClient, db: Session, shop_one_records: dict[str, Any]
) -> None:
    other = new_shop(client)
    db.rollback()
    before = business_snapshot(db)
    db.rollback()
    with_ids = [r for r in routes(app) if "{" in r[1]]
    assert len(with_ids) == 30
    for method, path in with_ids:
        kwargs: dict[str, Any] = {"headers": headers(other)}
        if method in ("POST", "PATCH"):
            kwargs["json"] = _body(path)
        response = call(client, method, path, **kwargs)
        assert response.status_code == 404, (method, path, response.status_code, response.text)
    assert business_snapshot(db) == before  # nothing in shop 1 changed
    db.rollback()
    # Shop 1 still sees and can use everything (the records really exist with these ids).
    assert client.get("/api/customers/1").status_code == 200
    assert client.get("/api/products/1").status_code == 200
    assert client.get("/api/ledger/transactions/1").status_code == 200


def test_another_shops_lists_and_reports_show_nothing_of_shop_one(
    app: FastAPI, client: TestClient, shop_one_records: dict[str, Any]
) -> None:
    other = new_shop(client)
    for method, path in routes(app):
        if method != "GET" or "{" in path or path in ("/api/health", "/api/capabilities"):
            continue
        response = client.get(path, headers=headers(other))
        assert response.status_code == 200, (path, response.text)
        body = response.text
        for secret in ("Ramesh", "9876543210", "Rice", "chawal", "50000", "800000"):
            assert secret not in body, (path, secret)


def test_password_hashes_and_tokens_never_appear_in_any_response(
    app: FastAPI, client: TestClient, shop_one_records: dict[str, Any]
) -> None:
    for method, path in routes(app):
        if method == "GET":
            body = call(client, method, path).text
            assert "scrypt$" not in body and TOKENS[1] not in body, path


# --- Shops (L5) -----------------------------------------------------------------------------


def test_shops_list_only_the_signed_in_shop_and_cannot_be_created(client: TestClient) -> None:
    other = new_shop(client, "Lakshmi Stores")
    assert [s["id"] for s in client.get("/api/shops").json()] == [1]
    assert [s["name"] for s in client.get("/api/shops", headers=headers(other)).json()] == ["Lakshmi Stores"]
    response = client.post("/api/shops", json={"name": "Anyone's shop"})
    assert response.status_code == 405


# --- Origin check on writes (CSRF) ------------------------------------------------------------


def test_a_write_from_another_website_is_refused_and_saves_nothing(client: TestClient, db: Session) -> None:
    before = business_snapshot(db)
    db.rollback()
    response = client.post(
        "/api/customers",
        json={"first_name": "Evil", "last_name": "Corp"},
        headers={"Origin": "https://evil.example"},
    )
    assert response.status_code == 403 and error_code(response) == "ORIGIN_NOT_ALLOWED"
    assert business_snapshot(db) == before
    db.rollback()
    # Login itself is protected too (login CSRF), and an opaque "null" origin is refused.
    for origin in ("https://evil.example", "null"):
        r = client.post("/api/auth/login", json={"username": "owner1", "password": OWNER_PASSWORD},
                        headers={"Origin": origin})
        assert r.status_code == 403


@pytest.mark.parametrize(
    ("origin", "host"),
    [
        ("http://localhost:5173", "testserver"),  # the configured frontend origin
        ("http://192.168.1.20:5173", "192.168.1.20:5173"),  # a phone on the LAN, through the proxy
    ],
)
def test_writes_from_the_app_itself_are_allowed(client: TestClient, origin: str, host: str) -> None:
    response = client.post(
        "/api/customers", json={"first_name": "Sita", "last_name": "Devi"}, headers={"Origin": origin, "Host": host}
    )
    assert response.status_code == 201, response.text


def test_a_write_without_origin_from_a_non_browser_client_is_allowed(client: TestClient) -> None:
    # curl, scripts and tests send no Origin and no Sec-Fetch-Site. They still need the session.
    response = client.post("/api/customers", json={"first_name": "Gita", "last_name": "Rao"})
    assert "origin" not in {k.lower() for k in response.request.headers}
    assert response.status_code == 201


@pytest.mark.parametrize(("site", "allowed"), [("same-origin", True), ("none", True),
                                                ("cross-site", False), ("same-site", False)])
def test_a_browser_write_without_origin_is_judged_by_sec_fetch_site(
    client: TestClient, db: Session, site: str, allowed: bool
) -> None:
    before = business_snapshot(db)
    db.rollback()
    response = client.post("/api/customers", json={"first_name": "Mala", "last_name": "Iyer"},
                           headers={"Sec-Fetch-Site": site})
    if allowed:
        assert response.status_code == 201
    else:
        assert response.status_code == 403 and error_code(response) == "ORIGIN_NOT_ALLOWED"
        assert business_snapshot(db) == before
    db.rollback()


def test_a_missing_origin_never_replaces_the_session(anonymous_client: TestClient) -> None:
    response = anonymous_client.post("/api/customers", json={"first_name": "Gita", "last_name": "Rao"})
    assert response.status_code == 401


def test_reads_are_not_blocked_by_the_origin_check(client: TestClient) -> None:
    # Reading from another site is governed by CORS (the browser hides the answer), not this check.
    assert client.get("/api/customers", headers={"Origin": "https://evil.example"}).status_code == 200


# --- Concurrency ------------------------------------------------------------------------------


def test_concurrent_logins_each_get_their_own_session(app: FastAPI, anonymous_client: TestClient, db: Session) -> None:
    # More simultaneous correct logins than the failure limit (5): every one succeeds with its own
    # session, because only failures count toward the lockout.
    from tests.api import owner_session

    owner_session(app, 1)
    db.rollback()
    n = 10
    barrier = threading.Barrier(n)
    tokens: list[str] = []
    codes: list[int] = []

    def login() -> None:
        with TestClient(app) as c:
            barrier.wait()
            r = c.post("/api/auth/login", json={"username": "owner1", "password": OWNER_PASSWORD})
            codes.append(r.status_code)
            tokens.append(c.cookies.get(COOKIE_NAME) or "")

    threads = [threading.Thread(target=login) for _ in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert codes == [200] * n
    assert len(set(tokens)) == n
    live = db.execute(text("SELECT count(*) FROM sessions WHERE revoked_at IS NULL")).scalar_one()
    db.rollback()
    assert live == n + 1  # the fixture's session + n logins
