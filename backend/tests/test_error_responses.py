"""Error replies and input bounds (FIN-13, FIN-14, QA D-08): one shape for every error, nothing the
caller sent is repeated, and a value the database or calendar cannot hold is refused with 422, not 500.

Routes and parameters are enumerated from the OpenAPI schema, so a new route without bounds fails here.
"""

import json
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.limits import MAX_DB_ID
from tests.api import create_product, headers, new_key, new_shop, opening_stock, register, sale
from tests.assistant_helpers import business_snapshot

HUGE = 10**30
SECRET = "S3cretPass"


def error(response: Any, status: int, code: str) -> dict[str, Any]:
    """Asserts the one error shape and returns `details`."""
    assert response.status_code == status, response.text
    body = response.json()
    assert set(body) == {"error"} and set(body["error"]) == {"code", "message", "details"}
    assert body["error"]["code"] == code
    assert isinstance(body["error"]["message"], str) and isinstance(body["error"]["details"], dict)
    return body["error"]["details"]


def invalid(response: Any) -> list[dict[str, Any]]:
    problems = error(response, 422, "VALIDATION_ERROR")["errors"]
    assert problems and all(set(p) == {"loc", "type", "msg"} for p in problems)
    return problems


def send(client: TestClient, method: str, url: str, body: Any) -> Any:
    """json.dumps by hand: unlike the client's `json=`, it can send NaN and lone surrogates."""
    return client.request(method, url, content=json.dumps(body), headers={"Content-Type": "application/json"})


def operations(app: FastAPI) -> list[tuple[str, str, dict[str, Any]]]:
    return [(m.upper(), p, op) for p, ops in app.openapi()["paths"].items() for m, op in ops.items()]


def params(op: dict[str, Any], where: str) -> list[dict[str, Any]]:
    return [p for p in op.get("parameters", []) if p["in"] == where]


def variants(schema: dict[str, Any]) -> list[dict[str, Any]]:
    return schema.get("anyOf", [schema])


# --- Ids -----------------------------------------------------------------------------------------


@pytest.mark.parametrize("value", [HUGE, -HUGE, MAX_DB_ID + 1])
def test_every_route_refuses_an_oversized_path_id(app: FastAPI, client: TestClient, db: Session, value: int) -> None:
    before = business_snapshot(db)
    db.rollback()
    checked = 0
    for method, path, op in operations(app):
        names = [p["name"] for p in params(op, "path")]
        if not names:
            continue
        url = path
        for name in names:
            url = url.replace("{" + name + "}", str(value))
        kwargs = {"json": {}} if "requestBody" in op else {}
        located = {tuple(p["loc"]) for p in invalid(client.request(method, url, **kwargs))}
        assert {("path", n) for n in names} <= located, (method, path)
        checked += 1
    assert checked == 30  # update when a route with an id in its path is added
    assert business_snapshot(db) == before


def test_every_integer_query_filter_is_bounded(app: FastAPI, client: TestClient) -> None:
    checked = []
    for method, path, op in operations(app):
        for p in params(op, "query"):
            if any(v.get("type") == "integer" for v in variants(p["schema"])):
                url = path.replace("{customer_id}", "1")
                for value in (HUGE, -HUGE):
                    assert invalid(client.request(method, url, params={p["name"]: value}))[0]["loc"] == ["query", p["name"]]
                checked.append((path, p["name"]))
    for expected in (("/api/ledger/transactions", "before_id"), ("/api/ledger/transactions", "customer_id"),
                     ("/api/purchases", "before_id"), ("/api/expenses", "before_id"),
                     ("/api/audit-events", "before_id"), ("/api/audit-events", "entity_id")):
        assert expected in checked


def test_every_id_in_a_request_schema_has_bounds(app: FastAPI) -> None:
    """Guards new request models: an id field without a maximum would crash on a huge value."""
    spec = app.openapi()
    todo = [op["requestBody"]["content"]["application/json"]["schema"] for _, _, op in operations(app)
            if "application/json" in op.get("requestBody", {}).get("content", {})]
    seen, ids = set(), []
    while todo:
        node = todo.pop()
        if isinstance(node, list):
            todo.extend(node)
        elif isinstance(node, dict):
            ref = node.get("$ref")
            if ref and ref not in seen:
                seen.add(ref)
                todo.append(spec["components"]["schemas"][ref.split("/")[-1]])
            for name, field in node.get("properties", {}).items():
                if name.endswith("_id"):
                    for v in variants(field):
                        if v.get("type") == "integer":
                            assert "maximum" in v, (node.get("title"), name)
                            ids.append(name)
            todo.extend(v for v in node.values() if isinstance(v, dict | list))
    assert {"customer_id", "product_id", "turn_id"} <= set(ids)


def confirmed(**body: Any) -> dict[str, Any]:
    return {**body, "confirmed": True, "idempotency_key": new_key()}


LINE = {"product_id": HUGE, "quantity_milli": 1000, "line_total_paise": 100}


@pytest.mark.parametrize(("path", "body"), [
    ("/api/ledger/sales", confirmed(total_paise=100, cash_paise=0, customer_id=HUGE)),
    ("/api/ledger/sales", confirmed(total_paise=100, cash_paise=100, lines=[LINE])),
    ("/api/ledger/repayments", confirmed(customer_id=HUGE, amount_paise=100, method="cash")),
    ("/api/inventory/adjustments", confirmed(product_id=HUGE, kind="opening", quantity_milli=1000)),
    ("/api/purchases", confirmed(lines=[LINE], paid_paise=0)),
    ("/api/voice/speech", {"turn_id": HUGE}),
])
def test_oversized_ids_in_a_body_are_refused_and_nothing_is_saved(
    client: TestClient, db: Session, path: str, body: dict[str, Any]
) -> None:
    before = business_snapshot(db)
    db.rollback()
    problems = invalid(client.post(path, json=body))
    assert [p["type"] for p in problems] == ["less_than_equal"]
    assert problems[0]["loc"][-1].endswith("_id")
    assert business_snapshot(db) == before


@pytest.mark.parametrize("value", [0, -1, 999, MAX_DB_ID])
def test_ids_that_fit_but_do_not_exist_are_still_not_found(client: TestClient, value: int) -> None:
    error(client.get(f"/api/products/{value}"), 404, "PRODUCT_NOT_FOUND")
    error(client.get(f"/api/customers/{value}"), 404, "CUSTOMER_NOT_FOUND")


def test_another_shop_id_is_still_403_however_large(client: TestClient) -> None:
    other = new_shop(client)
    for shop in (other, HUGE):
        error(client.get("/api/products", headers={"X-Shop-Id": str(shop)}), 403, "SHOP_ACCESS_DENIED")
    assert client.get("/api/products", headers=headers(other)).status_code == 200


def test_signed_out_requests_are_401_before_any_validation(anonymous_client: TestClient) -> None:
    error(anonymous_client.get(f"/api/products/{HUGE}"), 401, "NOT_AUTHENTICATED")


# --- Dates ---------------------------------------------------------------------------------------

DATE_FILTERS = [("/api/reports/daily", "date"), ("/api/reports/finances", "from"), ("/api/reports/finances", "to"),
                ("/api/business-brain/summary", "date"), ("/api/business-brain/best-sellers", "from"),
                ("/api/business-brain/best-sellers", "to")]


def test_the_date_filter_list_is_complete(app: FastAPI) -> None:
    found = {(path, p["name"]) for _, path, op in operations(app) for p in params(op, "query")
             if any(v.get("format") == "date" for v in variants(p["schema"]))}
    assert found == set(DATE_FILTERS)


@pytest.mark.parametrize(("path", "name"), DATE_FILTERS)
@pytest.mark.parametrize("value", ["0001-01-01", "1999-12-31", "2101-01-01", "9999-12-31", "not-a-date"])
def test_extreme_dates_are_refused(client: TestClient, path: str, name: str, value: str) -> None:
    assert invalid(client.get(path, params={name: value}))[0]["loc"] == ["query", name]


def test_the_first_and_last_allowed_dates_work(client: TestClient) -> None:
    for day in ("2000-01-01", "2100-12-31"):
        assert client.get("/api/reports/daily", params={"date": day}).status_code == 200
        assert client.get("/api/reports/finances", params={"from": day, "to": day}).status_code == 200
    for period in ("day", "week"):
        ok = client.get("/api/business-brain/summary", params={"period": period, "date": "2000-01-01"})
        assert ok.status_code == 200, ok.text


def test_business_date_rules_keep_their_own_codes(client: TestClient) -> None:
    error(client.get("/api/business-brain/summary", params={"date": "2030-01-01"}), 422, "BRAIN_DATE_IN_FUTURE")
    error(client.get("/api/reports/finances", params={"from": "2026-02-01", "to": "2026-01-01"}), 422, "REPORT_RANGE_INVALID")
    error(client.get("/api/reports/finances", params={"from": "2000-01-01", "to": "2100-12-31"}), 422, "REPORT_RANGE_TOO_LONG")


@pytest.mark.parametrize("day", ["0001-01-01", "9999-12-31"])
def test_extreme_purchase_and_expense_dates_are_refused(client: TestClient, day: str) -> None:
    product = create_product(client, "Maggi")
    line = {**LINE, "product_id": product["id"]}
    bought = client.post("/api/purchases/preview", json={"lines": [line], "paid_paise": 0, "purchased_on": day})
    assert [p["loc"] for p in invalid(bought)] == [["body", "purchased_on"]]
    spent = {"category": "transport", "amount_paise": 100, "paid_method": "cash", "spent_on": day}
    assert [p["loc"] for p in invalid(client.post("/api/expenses/preview", json=spent))] == [["body", "spent_on"]]
    spent["spent_on"] = "2026-11-01"
    assert client.post("/api/expenses/preview", json=spent).status_code == 200


# --- Nothing sent is repeated --------------------------------------------------------------------


@pytest.mark.parametrize(("content_type", "raw"), [
    ("application/json", '{"password": "%s"}'),  # missing username: FastAPI would echo the whole body
    ("application/json", '{"username": "x", "password": ["%s"]}'),
    ("application/json", '{"username": "x", "password": {"a": "%s"}}'),
    ("application/json", '{"username": 5, "password": "%s"}'),
    ("application/json", '{"username": "x", "password": "p", "%s": 1}'),  # the password as a field name
    ("application/json", '"%s"'),
    ("application/json", '["%s"]'),
    ("application/json", '{"username": "x", "password": "%s"'),  # broken JSON
    ("application/json", '{"username": NaN, "password": "%s"}'),  # was a 500
    ("text/plain", "password=%s"),
    ("application/x-www-form-urlencoded", "username=x&password=%s"),
])
def test_a_malformed_login_never_repeats_the_password(
    anonymous_client: TestClient, content_type: str, raw: str
) -> None:
    response = anonymous_client.post("/api/auth/login", content=raw % SECRET, headers={"Content-Type": content_type})
    invalid(response)
    assert SECRET not in response.text
    assert "ds_session" not in response.cookies


def test_a_wrong_login_keeps_its_own_answer(anonymous_client: TestClient) -> None:
    for password in (SECRET, SECRET * 2000, SECRET + "\ud800"):
        response = send(anonymous_client, "POST", "/api/auth/login", {"username": "owner1", "password": password})
        error(response, 401, "LOGIN_FAILED")
        assert SECRET not in response.text


def test_no_route_repeats_an_invalid_body(app: FastAPI, client: TestClient) -> None:
    checked = 0
    for method, path, op in operations(app):
        if "application/json" not in op.get("requestBody", {}).get("content", {}):
            continue
        response = client.request(method, path.replace("{", "").replace("}", ""), json=[SECRET])
        assert response.status_code == 422, (method, path, response.text)
        invalid(response)
        assert SECRET not in response.text, (method, path)
        url = path
        for p in params(op, "path"):
            url = url.replace("{" + p["name"] + "}", "1")
        response = client.request(method, url, json=[SECRET])
        assert SECRET not in response.text, (method, path)
        checked += 1
    assert checked >= 25


def test_an_unknown_field_is_named_only_when_it_looks_like_a_field(client: TestClient) -> None:
    body = {"category": "transport", "amount_paise": 100, "paid_method": "cash"}
    typo = invalid(client.post("/api/expenses/preview", json={**body, "spent_onn": "x"}))
    assert typo == [{"loc": ["body", "spent_onn"], "type": "extra_forbidden", "msg": "Extra inputs are not permitted"}]
    for odd in ("98765 43210 Ramesh", "a" * 41):
        problems = invalid(client.post("/api/expenses/preview", json={**body, odd: 1}))
        assert problems[0]["loc"] == ["body", "(unknown field)"]
    # A name that is not valid Unicode is refused for the body as a whole.
    assert invalid(send(client, "POST", "/api/expenses/preview", {**body, "x\ud800": 1}))[0]["loc"] == ["body"]


# --- Text and numbers JSON cannot carry back (the old error reply itself crashed) ----------------


@pytest.mark.parametrize(("path", "body"), [
    ("/api/customers", {"first_name": "A\ud800", "last_name": "B"}),
    ("/api/products", {"name": "A\ud800", "unit": "packet"}),
    ("/api/ledger/sales", confirmed(total_paise=100, cash_paise=100, note="n\ud800")),
    ("/api/expenses", confirmed(category="transport", amount_paise=100, paid_method="cash", note="n\ud800")),
    ("/api/ledger/sales", confirmed(total_paise=float("nan"), cash_paise=100)),
    ("/api/ledger/sales", confirmed(total_paise=float("inf"), cash_paise=100)),
])
def test_unencodable_input_is_refused(client: TestClient, db: Session, path: str, body: dict[str, Any]) -> None:
    before = business_snapshot(db)
    db.rollback()
    assert len(invalid(send(client, "POST", path, body))) == 1
    assert business_snapshot(db) == before


def test_a_chat_message_with_broken_unicode_is_refused(client: TestClient) -> None:
    conversation = client.post("/api/assistant/conversations", json={}).json()["id"]
    invalid(send(client, "POST", f"/api/assistant/conversations/{conversation}/messages", {"text": "hello \ud800"}))


# --- Routing errors and real server defects ------------------------------------------------------


def test_unknown_routes_and_methods_use_the_same_shape(client: TestClient) -> None:
    assert error(client.get("/api/nope"), 404, "ROUTE_NOT_FOUND") == {}
    wrong = client.delete("/api/customers")
    assert error(wrong, 405, "METHOD_NOT_ALLOWED") == {}
    assert wrong.headers["allow"]


def test_an_unreadable_body_is_still_400(client: TestClient) -> None:
    response = client.post("/api/products", content="[" * 100_000, headers={"Content-Type": "application/json"})
    error(response, 400, "BAD_REQUEST")


def test_an_unexpected_exception_stays_a_500_and_is_not_swallowed(app: FastAPI) -> None:
    @app.get("/api/boom")
    def boom() -> None:
        raise RuntimeError("internal detail at C:/secret/path")

    with TestClient(app, raise_server_exceptions=False) as quiet:
        response = quiet.get("/api/boom")
        assert error(response, 500, "INTERNAL_ERROR") == {}
        assert "secret" not in response.text and "RuntimeError" not in response.text
    # It still leaves the app, so the server logs the traceback and tests fail on it.
    with TestClient(app) as loud, pytest.raises(RuntimeError, match="internal detail"):
        loud.get("/api/boom")


def test_the_api_docs_describe_the_real_error_shape(app: FastAPI) -> None:
    spec = app.openapi()
    for method, path, op in operations(app):
        schema = op["responses"]["422"]["content"]["application/json"]["schema"]
        assert schema == {"$ref": "#/components/schemas/ErrorOut"}, (method, path)
    assert "HTTPValidationError" not in spec["components"]["schemas"]


# --- Chat: a very long number used to crash the turn ---------------------------------------------

LONG = "9" * 25


@pytest.mark.parametrize("message", [
    f"Ramesh paid {LONG} cash",
    f"Ramesh bought goods for {LONG} cash",
    f"how much does Ramesh owe {LONG}",
    f"Add customer Suresh Rao {LONG}",
    f"रमेश ने {LONG} नकद दिए",
    f"రమేష్ {LONG} నగదు ఇచ్చాడు",
    f"{'Ra' * 60} paid 200 cash",
    f"{'Ra' * 60} {'Ku' * 60} paid 200 cash",
    f"how much does {'Ra' * 60} owe",
    f"Add customer {'Ra' * 60} {'Ku' * 60} 9876543210",
])
def test_overlong_numbers_and_names_in_the_chat_get_a_reply_and_save_nothing(
    client: TestClient, db: Session, message: str
) -> None:
    ramesh = register(client, "Ramesh", "Kumar")
    sale(client, customer_id=ramesh["id"], total=1000, cash=0)
    before = business_snapshot(db)
    db.rollback()
    conversation = client.post("/api/assistant/conversations", json={}).json()["id"]
    response = client.post(f"/api/assistant/conversations/{conversation}/messages", json={"text": message})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["conversation"]["turns"][-1]["role"] == "assistant" and body["conversation"]["turns"][-1]["text"]
    assert business_snapshot(db) == before


def test_successful_replies_are_unchanged(client: TestClient) -> None:
    product = create_product(client, "Maggi")
    opening_stock(client, product["id"], 5000)
    body = client.get(f"/api/products/{product['id']}").json()
    assert "error" not in body and body["stock_milli"] == 5000
