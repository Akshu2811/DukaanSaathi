"""Round 3 Module 3: expenses (preview, confirmed idempotent commit, method never assumed,
categories, dates, reversal, audit, shop scoping, append-only)."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from tests.api import new_shop
from tests.api import error_code, expense, headers, new_key, post_expense


def count(db: Session, table: str) -> int:
    try:
        return int(db.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar_one())
    finally:
        db.rollback()


RENT = {"category": "rent", "amount_paise": 800_000, "paid_method": "cash", "note": "  December   rent "}


def test_preview_saves_nothing(client: TestClient, db: Session) -> None:
    r = client.post("/api/expenses/preview", json=RENT)
    assert r.status_code == 200, r.text
    assert r.json() == {
        "category": "rent", "amount_paise": 800_000, "paid_method": "cash", "spent_on": "2026-11-28",
        "note": "December rent",
    }  # fmt: skip
    assert count(db, "expenses") == 0 and count(db, "audit_events") == 0


@pytest.mark.parametrize("method", ["cash", "upi"])
def test_commit_records_the_expense_and_an_audit_event(client: TestClient, db: Session, method: str) -> None:
    e = expense(client, **{**RENT, "paid_method": method})
    assert (e["kind"], e["category"], e["amount_paise"], e["paid_method"]) == ("expense", "rent", 800_000, method)
    assert (e["spent_on"], e["note"], e["reversed_by_id"]) == ("2026-11-28", "December rent", None)
    rows = db.execute(text("SELECT action, entity_id FROM audit_events WHERE entity_type = 'expense'")).all()
    db.rollback()
    assert rows == [("expense.recorded", e["id"])]


def test_a_retry_with_the_same_key_returns_the_original(client: TestClient, db: Session) -> None:
    key = new_key()
    first = post_expense(client, key=key, **RENT)
    again = post_expense(client, key=key, **RENT)
    assert (first.status_code, again.status_code) == (201, 200)
    assert again.json()["replayed"] is True
    assert again.json()["expense"]["id"] == first.json()["expense"]["id"]
    assert count(db, "expenses") == 1
    other = post_expense(client, key=key, **{**RENT, "amount_paise": 1})
    assert (other.status_code, error_code(other)) == (409, "IDEMPOTENCY_KEY_REUSED")


@pytest.mark.parametrize(
    ("body", "status", "code"),
    [
        ({k: v for k, v in RENT.items() if k != "paid_method"}, 422, "VALIDATION_ERROR"),  # method never assumed
        ({**RENT, "paid_method": "card"}, 422, "VALIDATION_ERROR"),
        ({**RENT, "category": "stock"}, 422, "VALIDATION_ERROR"),
        ({**RENT, "amount_paise": 0}, 422, "VALIDATION_ERROR"),
        ({**RENT, "amount_paise": 100.5}, 422, "VALIDATION_ERROR"),  # never floats
        ({**RENT, "amount_paise": "500"}, 422, "VALIDATION_ERROR"),
        ({**RENT, "amount_paise": 1_000_000_001}, 422, "VALIDATION_ERROR"),
        ({**RENT, "spent_on": "2026-11-29"}, 422, "EXPENSE_DATE_IN_FUTURE"),
        ({**RENT, "extra": 1}, 422, "VALIDATION_ERROR"),
    ],
)
def test_invalid_expenses_save_nothing(client: TestClient, db: Session, body: dict, status: int, code: str) -> None:
    for url in ("/api/expenses/preview", None):
        r = client.post(url, json=body) if url else post_expense(client, **body)
        assert r.status_code == status, r.text
        if code != "VALIDATION_ERROR":  # schema errors use FastAPI's own body
            assert error_code(r) == code
    assert count(db, "expenses") == 0


def test_commit_requires_explicit_confirmation(client: TestClient, db: Session) -> None:
    r = client.post("/api/expenses", json={**RENT, "confirmed": False, "idempotency_key": new_key()})
    assert r.status_code == 422
    assert count(db, "expenses") == 0


def test_a_past_date_is_kept(client: TestClient) -> None:
    assert expense(client, **{**RENT, "spent_on": "2026-11-01"})["spent_on"] == "2026-11-01"


def test_reversal_preview_saves_nothing_and_commit_negates_once(client: TestClient, db: Session) -> None:
    e = expense(client, **RENT)
    url = f"/api/expenses/{e['id']}/reversal"
    p = client.post(f"{url}/preview", json={"reason": " entered twice "})
    assert p.status_code == 200 and p.json()["reason"] == "entered twice"
    assert count(db, "expenses") == 1
    key = new_key()
    r = client.post(url, json={"reason": "entered twice", "confirmed": True, "idempotency_key": key})
    assert r.status_code == 201, r.text
    rev = r.json()["expense"]
    assert (rev["kind"], rev["amount_paise"], rev["reverses_id"], rev["paid_method"]) == ("reversal", -800_000, e["id"], "cash")
    again = client.post(url, json={"reason": "entered twice", "confirmed": True, "idempotency_key": key})
    assert again.status_code == 200 and again.json()["replayed"] is True
    second = client.post(url, json={"reason": "again", "confirmed": True, "idempotency_key": new_key()})
    assert (second.status_code, error_code(second)) == (409, "ALREADY_REVERSED")
    assert client.get(f"/api/expenses/{e['id']}").json()["reversed_by_id"] == rev["id"]
    of_reversal = client.post(
        f"/api/expenses/{rev['id']}/reversal", json={"reason": "x", "confirmed": True, "idempotency_key": new_key()}
    )
    assert error_code(of_reversal) == "CANNOT_REVERSE_REVERSAL"
    blank = expense(client, **RENT)
    no_reason = client.post(f"/api/expenses/{blank['id']}/reversal/preview", json={"reason": "   "})
    assert error_code(no_reason) == "REVERSAL_REASON_REQUIRED"
    assert count(db, "expenses") == 3


def test_list_is_newest_first_and_pages(client: TestClient) -> None:
    ids = [expense(client, **{**RENT, "category": c})["id"] for c in ("rent", "electricity", "salary")]
    listed = client.get("/api/expenses").json()
    assert [x["id"] for x in listed] == ids[::-1]
    page = client.get("/api/expenses", params={"limit": 1, "before_id": ids[2]}).json()
    assert [x["id"] for x in page] == [ids[1]]


def test_another_shop_cannot_see_or_reverse(client: TestClient) -> None:
    other = new_shop(client, "Second Shop")
    e = expense(client, **RENT)
    assert client.get(f"/api/expenses/{e['id']}", headers=headers(other)).status_code == 404
    assert client.get("/api/expenses", headers=headers(other)).json() == []
    r = client.post(
        f"/api/expenses/{e['id']}/reversal", headers=headers(other),
        json={"reason": "x", "confirmed": True, "idempotency_key": new_key()},
    )  # fmt: skip
    assert (r.status_code, error_code(r)) == (404, "EXPENSE_NOT_FOUND")


def test_expenses_are_append_only_and_checked_in_the_database(client: TestClient, db: Session) -> None:
    e = expense(client, **RENT)
    for sql in (
        f"UPDATE expenses SET amount_paise = 1 WHERE id = {e['id']}",
        f"DELETE FROM expenses WHERE id = {e['id']}",
    ):
        with pytest.raises(IntegrityError, match="append-only"):
            db.execute(text(sql))
        db.rollback()
    bad = (
        "INSERT INTO expenses (shop_id, kind, category, amount_paise, paid_method, spent_on, idempotency_key, created_at) "
        "VALUES (1, 'expense', {cat}, {amt}, {method}, '2026-11-28', {key}, '2026-11-28 00:00:00')"
    )
    for i, (cat, amt, method) in enumerate(
        [("'rent'", -5, "'cash'"), ("'stock'", 5, "'cash'"), ("'rent'", 5, "NULL"), ("'rent'", 5, "'card'")]
    ):
        with pytest.raises(IntegrityError):
            db.execute(text(bad.format(cat=cat, amt=amt, method=method, key=f"'bad{i}'")))
        db.rollback()
