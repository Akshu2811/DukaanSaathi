"""Round 3 Module 2: purchases (preview, confirmed idempotent commit, stock, payment status,
reversal, shop scoping, append-only)."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from tests.api import new_shop
from tests.api import create_product, error_code, headers, new_key, opening_stock, post_purchase, purchase, stock


@pytest.fixture
def rice(client: TestClient) -> dict:
    return create_product(client, "Rice", "kg")


@pytest.fixture
def maggi(client: TestClient) -> dict:
    return create_product(client, "Maggi", "packet")


def count(db: Session, table: str) -> int:
    try:
        return int(db.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar_one())
    finally:
        db.rollback()


def one_line(product: dict, qty: int = 10_000, total: int = 50_000) -> list[dict]:
    return [{"product_id": product["id"], "quantity_milli": qty, "line_total_paise": total}]


def test_preview_saves_nothing_and_shows_stock_and_status(client: TestClient, db: Session, rice: dict) -> None:
    opening_stock(client, rice["id"], 2_000)
    r = client.post(
        "/api/purchases/preview",
        json={"lines": one_line(rice), "paid_paise": 20_000, "paid_method": "cash", "supplier_name": "  Sharma   Traders "},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["payment_status"] == "partial"
    assert body["outstanding_paise"] == 30_000
    assert body["supplier_name"] == "Sharma Traders"
    assert body["purchased_on"] == "2026-11-28"
    assert (body["lines"][0]["stock_before_milli"], body["lines"][0]["stock_after_milli"]) == (2_000, 12_000)
    assert count(db, "purchases") == 0 and count(db, "purchase_lines") == 0
    assert stock(client, rice["id"]) == 2_000


@pytest.mark.parametrize(
    ("paid", "method", "status", "outstanding"),
    [(50_000, "cash", "paid", 0), (50_000, "upi", "paid", 0), (10_000, "upi", "partial", 40_000), (0, None, "unpaid", 50_000)],
)
def test_commit_records_payment_status_and_adds_stock(
    client: TestClient, rice: dict, paid: int, method: str | None, status: str, outstanding: int
) -> None:
    p = purchase(client, lines=one_line(rice), paid_paise=paid, paid_method=method)
    assert (p["payment_status"], p["outstanding_paise"], p["total_paise"]) == (status, outstanding, 50_000)
    assert p["paid_method"] == method
    assert p["lines"][0]["movement_id"] is not None
    assert stock(client, rice["id"]) == 10_000


def test_commit_needs_explicit_confirmation(client: TestClient, db: Session, rice: dict) -> None:
    body = {"lines": one_line(rice), "paid_paise": 0, "idempotency_key": new_key()}
    assert client.post("/api/purchases", json=body).status_code == 422
    assert client.post("/api/purchases", json={**body, "confirmed": False}).status_code == 422
    assert count(db, "purchases") == 0
    assert stock(client, rice["id"]) == 0


def test_replay_returns_the_same_purchase_and_adds_stock_once(client: TestClient, db: Session, rice: dict) -> None:
    key = new_key()
    first = post_purchase(client, key=key, lines=one_line(rice), paid_paise=0)
    again = post_purchase(client, key=key, lines=one_line(rice), paid_paise=0)
    assert (first.status_code, again.status_code) == (201, 200)
    assert again.json()["replayed"] is True
    assert again.json()["purchase"]["id"] == first.json()["purchase"]["id"]
    assert stock(client, rice["id"]) == 10_000
    assert count(db, "purchases") == 1


def test_same_key_for_a_different_purchase_is_a_conflict(client: TestClient, rice: dict) -> None:
    key = new_key()
    post_purchase(client, key=key, lines=one_line(rice), paid_paise=0)
    r = post_purchase(client, key=key, lines=one_line(rice, qty=11_000), paid_paise=0)
    assert r.status_code == 409 and error_code(r) == "IDEMPOTENCY_KEY_REUSED"
    assert stock(client, rice["id"]) == 10_000


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ({"paid_paise": 10_000}, "PAYMENT_METHOD_REQUIRED"),
        ({"paid_paise": 0, "paid_method": "cash"}, "PAYMENT_METHOD_WITHOUT_PAYMENT"),
        ({"paid_paise": 60_000, "paid_method": "cash"}, "PURCHASE_PAID_EXCEEDS_TOTAL"),
        ({"paid_paise": 0, "total_paise": 40_000}, "PURCHASE_TOTAL_MISMATCH"),
        ({"paid_paise": 0, "purchased_on": "2026-11-29"}, "PURCHASE_DATE_IN_FUTURE"),
    ],
)
def test_invalid_purchases_are_refused_and_save_nothing(
    client: TestClient, db: Session, rice: dict, body: dict, code: str
) -> None:
    for path in ("/api/purchases/preview", "/api/purchases"):
        r = client.post(path, json={"lines": one_line(rice), **body, "confirmed": True, "idempotency_key": new_key()}
                        if path == "/api/purchases" else {"lines": one_line(rice), **body})  # fmt: skip
        assert r.status_code == 422 and error_code(r) == code, r.text
    assert count(db, "purchases") == 0 and stock(client, rice["id"]) == 0


def test_backdated_purchase_is_allowed(client: TestClient, rice: dict) -> None:
    p = purchase(client, lines=one_line(rice), paid_paise=0, purchased_on="2026-11-20")
    assert p["purchased_on"] == "2026-11-20"


def test_floats_and_bad_quantities_are_refused(client: TestClient, rice: dict, maggi: dict) -> None:
    assert client.post("/api/purchases/preview", json={"lines": one_line(rice, total=500.0), "paid_paise": 0}).status_code == 422
    r = client.post("/api/purchases/preview", json={"lines": one_line(maggi, qty=1_500, total=1_000), "paid_paise": 0})
    assert r.status_code == 422 and error_code(r) == "QUANTITY_NOT_WHOLE"
    dup = one_line(rice) + one_line(rice)
    r = client.post("/api/purchases/preview", json={"lines": dup, "paid_paise": 0})
    assert r.status_code == 422 and error_code(r) == "DUPLICATE_PRODUCT_LINE"


def test_multi_line_purchase_and_untracked_product(client: TestClient, rice: dict) -> None:
    tea = create_product(client, "Tea glass", "piece", track_stock=False)
    lines = one_line(rice) + [{"product_id": tea["id"], "quantity_milli": 5_000, "line_total_paise": 2_500}]
    p = purchase(client, lines=lines, paid_paise=52_500, paid_method="upi")
    assert p["total_paise"] == 52_500
    assert p["lines"][1]["movement_id"] is None
    assert stock(client, rice["id"]) == 10_000
    assert stock(client, tea["id"]) is None


def test_inactive_product_is_refused(client: TestClient, rice: dict) -> None:
    client.patch(f"/api/products/{rice['id']}", json={"is_active": False})
    r = client.post("/api/purchases/preview", json={"lines": one_line(rice), "paid_paise": 0})
    assert r.status_code == 422 and error_code(r) == "PRODUCT_INACTIVE"


def test_purchase_is_shop_scoped(client: TestClient, rice: dict) -> None:
    other = new_shop(client, "Second Shop")
    r = client.post("/api/purchases/preview", json={"lines": one_line(rice), "paid_paise": 0}, headers=headers(other))
    assert r.status_code == 404 and error_code(r) == "PRODUCT_NOT_FOUND"
    p = purchase(client, lines=one_line(rice), paid_paise=0)
    assert client.get(f"/api/purchases/{p['id']}", headers=headers(other)).status_code == 404
    assert client.get("/api/purchases", headers=headers(other)).json() == []


def test_purchase_writes_an_audit_event(client: TestClient, rice: dict) -> None:
    p = purchase(client, lines=one_line(rice), paid_paise=0)
    events = client.get("/api/audit-events").json()
    recorded = [e for e in events if e["action"] == "purchase.recorded"]
    assert recorded and recorded[0]["entity_id"] == p["id"]
    assert recorded[0]["after"]["payment_status"] == "unpaid"


def test_reversal_takes_stock_back_out_and_is_idempotent(client: TestClient, db: Session, rice: dict) -> None:
    p = purchase(client, lines=one_line(rice), paid_paise=20_000, paid_method="cash")
    preview = client.post(f"/api/purchases/{p['id']}/reversal/preview", json={"reason": "wrong entry"})
    assert preview.status_code == 200, preview.text
    assert preview.json()["lines"][0]["stock_after_milli"] == 0
    assert stock(client, rice["id"]) == 10_000
    key = new_key()
    body = {"reason": "wrong entry", "confirmed": True, "idempotency_key": key}
    first = client.post(f"/api/purchases/{p['id']}/reversal", json=body)
    again = client.post(f"/api/purchases/{p['id']}/reversal", json=body)
    assert (first.status_code, again.status_code) == (201, 200)
    rev = first.json()["purchase"]
    assert (rev["kind"], rev["total_paise"], rev["paid_paise"], rev["reverses_id"]) == ("reversal", -50_000, -20_000, p["id"])
    assert stock(client, rice["id"]) == 0
    assert client.get(f"/api/purchases/{p['id']}").json()["reversed_by_id"] == rev["id"]
    second = client.post(f"/api/purchases/{p['id']}/reversal", json={**body, "idempotency_key": new_key()})
    assert second.status_code == 409 and error_code(second) == "ALREADY_REVERSED"
    r = client.post(f"/api/purchases/{rev['id']}/reversal/preview", json={"reason": "x"})
    assert error_code(r) == "CANNOT_REVERSE_REVERSAL"
    assert count(db, "purchases") == 2


def test_reversal_refused_when_the_goods_were_already_used(client: TestClient, rice: dict) -> None:
    from tests.api import post_adjustment

    p = purchase(client, lines=one_line(rice), paid_paise=0)
    post_adjustment(client, product_id=rice["id"], kind="adjustment", delta_milli=-4_000, reason="spilled")
    r = client.post(
        f"/api/purchases/{p['id']}/reversal", json={"reason": "wrong", "confirmed": True, "idempotency_key": new_key()}
    )
    assert r.status_code == 422 and error_code(r) == "STOCK_WOULD_GO_NEGATIVE"
    assert stock(client, rice["id"]) == 6_000


def test_reversal_needs_a_reason(client: TestClient, rice: dict) -> None:
    p = purchase(client, lines=one_line(rice), paid_paise=0)
    r = client.post(f"/api/purchases/{p['id']}/reversal/preview", json={"reason": "   "})
    assert error_code(r) == "REVERSAL_REASON_REQUIRED"


@pytest.mark.parametrize("table", ["purchases", "purchase_lines"])
def test_purchase_tables_are_append_only(client: TestClient, db: Session, rice: dict, table: str) -> None:
    purchase(client, lines=one_line(rice), paid_paise=0)
    for sql in (f"UPDATE {table} SET id = id", f"DELETE FROM {table}"):
        with pytest.raises(IntegrityError):
            db.execute(text(sql))
        db.rollback()


def test_purchase_line_must_match_its_purchase_shop(client: TestClient, db: Session, rice: dict) -> None:
    other = new_shop(client, "Second Shop")
    p = purchase(client, lines=one_line(rice), paid_paise=0)
    with pytest.raises(IntegrityError):
        db.execute(
            text("INSERT INTO purchase_lines (shop_id, purchase_id, product_id, quantity_milli, line_total_paise) "
                 "VALUES (:s, :p, :r, 1000, 100)"),
            {"s": other, "p": p["id"], "r": rice["id"]},
        )  # fmt: skip
    db.rollback()


def test_list_purchases_newest_first(client: TestClient, rice: dict) -> None:
    a = purchase(client, lines=one_line(rice), paid_paise=0)
    b = purchase(client, lines=one_line(rice, qty=1_000, total=5_000), paid_paise=0)
    ids = [p["id"] for p in client.get("/api/purchases").json()]
    assert ids == [b["id"], a["id"]]
