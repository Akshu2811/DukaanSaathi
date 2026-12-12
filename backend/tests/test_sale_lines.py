"""Round 3 Module 2: product lines on ledger sales (stock out, STOCK_INSUFFICIENT, replay,
reversal restores stock). A sale without lines must stay exactly a Round 2 sale."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from tests.api import create_product, error_code, headers, new_key, opening_stock, post_reversal, register, sale, stock
from tests.api import new_shop


@pytest.fixture
def rice(client: TestClient) -> dict:
    product = create_product(client, "Rice", "kg")
    opening_stock(client, product["id"], 10_000)
    return product


def count(db: Session, table: str) -> int:
    try:
        return int(db.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar_one())
    finally:
        db.rollback()


def body(lines: list[dict], total: int, cash: int, **extra: object) -> dict:
    return {"total_paise": total, "cash_paise": cash, "lines": lines, **extra}


def line(product: dict, qty: int, total: int) -> dict:
    return {"product_id": product["id"], "quantity_milli": qty, "line_total_paise": total}


def commit(client: TestClient, payload: dict, key: str | None = None, shop: int | None = None):
    return client.post(
        "/api/ledger/sales", json={**payload, "confirmed": True, "idempotency_key": key or new_key()}, headers=headers(shop)
    )


def test_round_2_sale_without_lines_is_unchanged(client: TestClient, db: Session, rice: dict) -> None:
    result = sale(client, total=5_000, cash=5_000)
    assert "sale_lines" not in result  # the Round 2 response shape, unchanged
    assert result["transaction"]["total_paise"] == 5_000
    preview = client.post("/api/ledger/sales/preview", json={"total_paise": 5_000, "cash_paise": 5_000})
    assert "lines" not in preview.json()
    assert count(db, "sale_lines") == 0
    assert stock(client, rice["id"]) == 10_000


def test_preview_with_lines_shows_stock_and_saves_nothing(client: TestClient, db: Session, rice: dict) -> None:
    r = client.post("/api/ledger/sales/preview", json=body([line(rice, 2_000, 12_000)], 12_000, 12_000))
    assert r.status_code == 200, r.text
    got = r.json()["lines"][0]
    assert (got["stock_before_milli"], got["stock_after_milli"], got["track_stock"]) == (10_000, 8_000, True)
    assert count(db, "transactions") == 0 and count(db, "sale_lines") == 0
    assert stock(client, rice["id"]) == 10_000


def test_sale_with_lines_takes_stock_out(client: TestClient, db: Session, rice: dict) -> None:
    r = commit(client, body([line(rice, 2_500, 15_000)], 15_000, 15_000))
    assert r.status_code == 201, r.text
    lines = r.json()["sale_lines"]
    assert lines[0]["quantity_milli"] == 2_500 and lines[0]["movement_id"] is not None
    assert stock(client, rice["id"]) == 7_500
    assert count(db, "sale_lines") == 1


def test_credit_sale_with_lines_keeps_the_ledger_rules(client: TestClient, rice: dict) -> None:
    ramesh = register(client, "Ramesh", "Kumar")
    r = commit(client, body([line(rice, 1_000, 6_000)], 6_000, 1_000, customer_id=ramesh["id"]))
    assert r.status_code == 201, r.text
    assert r.json()["transaction"]["credit_paise"] == 5_000
    r = commit(client, body([line(rice, 1_000, 6_000)], 6_000, 1_000))
    assert error_code(r) == "CREDIT_REQUIRES_CUSTOMER"


def test_insufficient_stock_blocks_the_sale(client: TestClient, db: Session, rice: dict) -> None:
    r = commit(client, body([line(rice, 11_000, 60_000)], 60_000, 60_000))
    assert r.status_code == 422 and error_code(r) == "STOCK_INSUFFICIENT"
    assert r.json()["error"]["details"]["stock_milli"] == 10_000
    assert count(db, "transactions") == 0
    assert stock(client, rice["id"]) == 10_000


def test_untracked_product_sells_freely(client: TestClient) -> None:
    tea = create_product(client, "Tea glass", "piece", track_stock=False)
    r = commit(client, body([line(tea, 3_000, 3_000)], 3_000, 3_000))
    assert r.status_code == 201, r.text
    assert r.json()["sale_lines"][0]["movement_id"] is None


@pytest.mark.parametrize(
    ("lines_total", "sale_total", "code"),
    [(12_000, 13_000, "SALE_LINES_TOTAL_MISMATCH")],
)
def test_lines_must_add_up_to_the_total(client: TestClient, rice: dict, lines_total: int, sale_total: int, code: str) -> None:
    r = commit(client, body([line(rice, 2_000, lines_total)], sale_total, sale_total))
    assert r.status_code == 422 and error_code(r) == code
    assert stock(client, rice["id"]) == 10_000


def test_empty_lines_and_floats_are_refused(client: TestClient, rice: dict) -> None:
    assert commit(client, body([], 1_000, 1_000)).status_code == 422
    assert commit(client, body([line(rice, 1_000, 1_000.0)], 1_000, 1_000)).status_code == 422


def test_replay_returns_the_same_sale_and_takes_stock_once(client: TestClient, db: Session, rice: dict) -> None:
    key = new_key()
    payload = body([line(rice, 2_000, 12_000)], 12_000, 12_000)
    first, again = commit(client, payload, key), commit(client, payload, key)
    assert (first.status_code, again.status_code) == (201, 200)
    assert again.json()["replayed"] is True and again.json()["sale_lines"] is not None
    assert stock(client, rice["id"]) == 8_000
    assert count(db, "transactions") == 1


def test_same_key_with_different_lines_is_a_conflict(client: TestClient, rice: dict) -> None:
    key = new_key()
    commit(client, body([line(rice, 2_000, 12_000)], 12_000, 12_000), key)
    r = commit(client, body([line(rice, 3_000, 12_000)], 12_000, 12_000), key)
    assert r.status_code == 409 and error_code(r) == "IDEMPOTENCY_KEY_REUSED"
    r = commit(client, {"total_paise": 12_000, "cash_paise": 12_000}, key)
    assert r.status_code == 409 and error_code(r) == "IDEMPOTENCY_KEY_REUSED"
    assert stock(client, rice["id"]) == 8_000


def test_reversing_the_sale_puts_the_stock_back(client: TestClient, rice: dict) -> None:
    tx = commit(client, body([line(rice, 2_000, 12_000)], 12_000, 12_000)).json()["transaction"]
    assert stock(client, rice["id"]) == 8_000
    r = post_reversal(client, tx["id"])
    assert r.status_code == 201, r.text
    assert stock(client, rice["id"]) == 10_000
    events = [e["action"] for e in client.get("/api/audit-events").json()]
    assert "sale.lines_recorded" in events and "sale.stock_restored" in events


def test_reversing_a_round_2_sale_touches_no_stock(client: TestClient, db: Session, rice: dict) -> None:
    tx = sale(client, total=5_000, cash=5_000)["transaction"]
    before = count(db, "stock_movements")
    assert post_reversal(client, tx["id"]).status_code == 201
    assert count(db, "stock_movements") == before


def test_sale_lines_are_shop_scoped(client: TestClient, rice: dict) -> None:
    other = new_shop(client, "Second Shop")
    r = commit(client, body([line(rice, 1_000, 6_000)], 6_000, 6_000), shop=other)
    assert r.status_code == 404 and error_code(r) == "PRODUCT_NOT_FOUND"


def test_sale_lines_are_append_only(client: TestClient, db: Session, rice: dict) -> None:
    commit(client, body([line(rice, 1_000, 6_000)], 6_000, 6_000))
    for sql in ("UPDATE sale_lines SET id = id", "DELETE FROM sale_lines"):
        with pytest.raises(IntegrityError):
            db.execute(text(sql))
        db.rollback()
