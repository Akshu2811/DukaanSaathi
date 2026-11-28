"""Balances, history, reversals, and the append-only guarantees."""

from typing import Any

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.core.db import Base
from tests.api import (
    balance,
    error_code,
    post_reversal,
    register,
    repay,
    sale,
    transaction_count,
)


def ledger(client: TestClient, customer_id: int) -> dict[str, Any]:
    response = client.get(f"/api/customers/{customer_id}/ledger")
    assert response.status_code == 200, response.text
    return response.json()


def test_multiple_transactions_consolidate_into_one_balance(client: TestClient) -> None:
    c = register(client, "Ramesh", "Kumar")
    sale(client, customer_id=c["id"], total=30_000, cash=0)
    sale(client, customer_id=c["id"], total=50_000, cash=30_000)
    sale(client, customer_id=c["id"], total=10_000, cash=10_000)
    repay(client, customer_id=c["id"], amount=15_000)

    assert balance(client, c["id"]) == 35_000
    book = ledger(client, c["id"])
    assert book["balance_paise"] == 35_000
    # Each transaction stays separately visible, newest first, with a running balance.
    assert [e["kind"] for e in book["entries"]] == ["repayment", "sale", "sale", "sale"]
    assert [e["balance_after_paise"] for e in book["entries"]] == [35_000, 50_000, 50_000, 30_000]


def test_different_customers_have_separate_balances(client: TestClient) -> None:
    kumar = register(client, "Ramesh", "Kumar")
    reddy = register(client, "Ramesh", "Reddy")
    sale(client, customer_id=kumar["id"], total=10_000, cash=0)
    sale(client, customer_id=reddy["id"], total=25_000, cash=5_000)
    repay(client, customer_id=kumar["id"], amount=4_000)

    assert balance(client, kumar["id"]) == 6_000
    assert balance(client, reddy["id"]) == 20_000
    listed = {r["id"]: r["balance_paise"] for r in client.get("/api/customers").json()}
    assert listed == {kumar["id"]: 6_000, reddy["id"]: 20_000}
    assert len(ledger(client, kumar["id"])["entries"]) == 2
    assert len(ledger(client, reddy["id"])["entries"]) == 1


def test_walk_in_sales_do_not_affect_any_customer(client: TestClient) -> None:
    c = register(client, "Ramesh", "Kumar")
    sale(client, total=99_900, cash=99_900)
    assert balance(client, c["id"]) == 0


def test_history_is_newest_first_with_filters_and_paging(client: TestClient) -> None:
    c = register(client, "Ramesh", "Kumar")
    ids = [
        sale(client, customer_id=c["id"], total=1_000, cash=0)["transaction"]["id"],
        sale(client, total=2_000, cash=2_000)["transaction"]["id"],
        repay(client, customer_id=c["id"], amount=500)["transaction"]["id"],
    ]
    all_rows = client.get("/api/ledger/transactions").json()
    assert [r["id"] for r in all_rows] == ids[::-1]

    by_customer = client.get(f"/api/ledger/transactions?customer_id={c['id']}").json()
    assert [r["id"] for r in by_customer] == [ids[2], ids[0]]

    sales_only = client.get("/api/ledger/transactions?kind=sale").json()
    assert [r["id"] for r in sales_only] == [ids[1], ids[0]]

    page = client.get(f"/api/ledger/transactions?before_id={ids[2]}&limit=1").json()
    assert [r["id"] for r in page] == [ids[1]]


def test_reversing_a_sale(client: TestClient) -> None:
    c = register(client, "Ramesh", "Kumar")
    original = sale(client, customer_id=c["id"], total=50_000, cash=20_000)["transaction"]
    assert balance(client, c["id"]) == 30_000

    preview = client.post(
        f"/api/ledger/transactions/{original['id']}/reversal/preview",
        json={"reason": "Wrong amount"},
    ).json()
    assert (preview["balance_before_paise"], preview["balance_after_paise"]) == (30_000, 0)
    assert transaction_count(client) == 1

    response = post_reversal(client, original["id"], reason="Wrong amount")
    assert response.status_code == 201
    reversal = response.json()["transaction"]
    assert reversal["kind"] == "reversal"
    assert reversal["reverses_id"] == original["id"]
    assert reversal["reason"] == "Wrong amount"
    assert (reversal["total_paise"], reversal["cash_paise"], reversal["credit_paise"]) == (
        -50_000,
        -20_000,
        -30_000,
    )
    assert response.json()["customer_balance_paise"] == 0
    assert balance(client, c["id"]) == 0

    # The original is untouched and traceably linked to its reversal.
    stored = client.get(f"/api/ledger/transactions/{original['id']}").json()
    assert stored["total_paise"] == 50_000
    assert stored["reversed_by_id"] == reversal["id"]
    assert transaction_count(client) == 2


def test_reversing_a_repayment_restores_the_balance(client: TestClient) -> None:
    c = register(client, "Ramesh", "Kumar")
    sale(client, customer_id=c["id"], total=10_000, cash=0)
    payment = repay(client, customer_id=c["id"], amount=4_000)["transaction"]
    post_reversal(client, payment["id"])
    assert balance(client, c["id"]) == 10_000


def test_transaction_cannot_be_reversed_twice(client: TestClient) -> None:
    tx = sale(client, total=1_000, cash=1_000)["transaction"]
    first = post_reversal(client, tx["id"])
    second = post_reversal(client, tx["id"])
    assert second.status_code == 409
    assert error_code(second) == "ALREADY_REVERSED"
    assert second.json()["error"]["details"]["reversal_id"] == first.json()["transaction"]["id"]


def test_reversal_cannot_be_reversed(client: TestClient) -> None:
    tx = sale(client, total=1_000, cash=1_000)["transaction"]
    reversal = post_reversal(client, tx["id"]).json()["transaction"]
    response = post_reversal(client, reversal["id"])
    assert error_code(response) == "CANNOT_REVERSE_REVERSAL"


def test_reversal_that_would_create_an_advance_is_rejected(client: TestClient) -> None:
    c = register(client, "Ramesh", "Kumar")
    credit_sale = sale(client, customer_id=c["id"], total=10_000, cash=0)["transaction"]
    payment = repay(client, customer_id=c["id"], amount=10_000)["transaction"]

    response = post_reversal(client, credit_sale["id"])
    assert error_code(response) == "REVERSAL_WOULD_CREATE_ADVANCE"
    assert balance(client, c["id"]) == 0

    # Reversing in the right order works.
    post_reversal(client, payment["id"])
    assert post_reversal(client, credit_sale["id"]).status_code == 201
    assert balance(client, c["id"]) == 0


def test_reversal_only_adds_a_row_and_leaves_every_other_row_untouched(
    client: TestClient, db: Session
) -> None:
    a = register(client, "Ramesh", "Kumar")
    b = register(client, "Lakshmi", "Devi")
    target = sale(client, customer_id=a["id"], total=10_000, cash=0)["transaction"]
    sale(client, customer_id=a["id"], total=5_000, cash=1_000)
    sale(client, customer_id=b["id"], total=7_000, cash=0)
    repay(client, customer_id=b["id"], amount=2_000)
    before = [tuple(r) for r in db.execute(text("SELECT * FROM transactions ORDER BY id"))]
    db.rollback()

    reversal = post_reversal(client, target["id"]).json()["transaction"]

    after = [tuple(r) for r in db.execute(text("SELECT * FROM transactions ORDER BY id"))]
    db.rollback()  # every transaction takes the SQLite write lock; release it before more requests
    assert after[: len(before)] == before  # every existing row, including the original, unchanged
    assert len(after) == len(before) + 1
    assert after[-1][0] == reversal["id"]
    assert balance(client, a["id"]) == 4_000
    assert balance(client, b["id"]) == 5_000

    listed = {t["id"]: t for t in client.get("/api/ledger/transactions").json()}
    assert listed[target["id"]]["reversed_by_id"] == reversal["id"]
    assert listed[reversal["id"]]["reverses_id"] == target["id"]
    assert [t["id"] for t in listed.values() if t["reversed_by_id"]] == [target["id"]]


def test_reversal_requires_a_reason(client: TestClient) -> None:
    tx = sale(client, total=1_000, cash=1_000)["transaction"]
    response = post_reversal(client, tx["id"], reason="   ")
    assert error_code(response) == "REVERSAL_REASON_REQUIRED"
    assert transaction_count(client) == 1


def test_reversing_unknown_transaction_is_404(client: TestClient) -> None:
    assert post_reversal(client, 999).status_code == 404


def test_database_rejects_updates_and_deletes(client: TestClient, db: Session) -> None:
    tx = sale(client, total=1_000, cash=1_000)["transaction"]
    with pytest.raises(DBAPIError, match="append-only"):
        db.execute(text("UPDATE transactions SET total_paise = 1 WHERE id = :id"), {"id": tx["id"]})
    db.rollback()
    with pytest.raises(DBAPIError, match="append-only"):
        db.execute(text("DELETE FROM transactions WHERE id = :id"), {"id": tx["id"]})
    db.rollback()


def test_database_rejects_credit_without_customer(client: TestClient, db: Session) -> None:
    with pytest.raises(DBAPIError):
        db.execute(
            text(
                "INSERT INTO transactions (shop_id, kind, total_paise, cash_paise, credit_paise, "
                "repayment_paise, balance_delta_paise, occurred_at, created_at) "
                "VALUES (1, 'sale', 100, 0, 100, 0, 100, '2026-01-01', '2026-01-01')"
            )
        )
    db.rollback()


def test_database_rejects_inconsistent_sale_split(client: TestClient, db: Session) -> None:
    c = register(client, "Ramesh", "Kumar")
    with pytest.raises(DBAPIError):
        db.execute(
            text(
                "INSERT INTO transactions (shop_id, customer_id, kind, total_paise, cash_paise, "
                "credit_paise, repayment_paise, balance_delta_paise, occurred_at, created_at) "
                "VALUES (1, :c, 'sale', 100, 50, 60, 0, 60, '2026-01-01', '2026-01-01')"
            ),
            {"c": c["id"]},
        )
    db.rollback()


def test_models_match_migrations(db: Session) -> None:
    context = MigrationContext.configure(db.connection())
    assert compare_metadata(context, Base.metadata) == []
