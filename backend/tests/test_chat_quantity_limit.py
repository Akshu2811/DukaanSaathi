"""The quantity limit in the chat (final Git review, 13 Dec 2026).

The forms refuse a quantity of zero or above 1,000,000 units in the request schema, but the chat
reads quantities from a message, and a product that does not track stock skipped the only other
check. Every quantity is now checked in `inventory.lines.plan_lines`, which the preview and the
confirmation both use. These tests compare every row of the business tables, not only replies."""

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.errors import DomainError
from app.core.quantity import MAX_QUANTITY_MILLI, QuantityMilli, require_quantity_in_range
from app.modules.assistant.locales import en, hi, te
from tests.api import create_product, opening_stock, stock
from tests.assistant_helpers import Chat, business_snapshot

LIMIT = 1_000_000
TOO_LARGE = [LIMIT + 1, 5_000_000, 99_999_999_999_999_999, 10**26]
LOCALE = {"en": en, "hi": hi, "te": te}


def refusal(language: str, code: str) -> str:
    return LOCALE[language].error(str, code, {})


@pytest.fixture
def untracked(client: TestClient) -> dict[str, Any]:
    product = create_product(client, "Maggi", "packet")
    response = client.patch(f"/api/products/{product['id']}", json={"track_stock": False})
    assert response.status_code == 200, response.text
    return product


@pytest.fixture
def tracked(client: TestClient) -> dict[str, Any]:
    return create_product(client, "Salt", "packet")


def sale(units: int, product: str = "Maggi") -> list[str]:
    return [f"Cash sale of {units} packets of {product} for 200"]


def purchase(units: int, product: str = "Maggi") -> list[str]:
    return [f"I bought {units} packets of {product} for 200", "nothing"]


FLOWS = pytest.mark.parametrize("flow", [sale, purchase], ids=["sale", "purchase"])


def talk(client: TestClient, messages: list[str]) -> Chat:
    chat = Chat(client)
    for message in messages:
        chat.send(message)
    return chat


def rows(db: Session, sql: str) -> list[tuple[Any, ...]]:
    try:
        return [tuple(r) for r in db.execute(text(sql))]
    finally:
        db.rollback()


def assert_refused(chat: Chat, code: str = "QUANTITY_TOO_LARGE") -> None:
    assert chat.reply == refusal("en", code)
    assert chat.step == "idle" and chat.action is None and chat.last.get("pending_purchase") is None


# --- refused before a preview exists ------------------------------------------------------------


@FLOWS
@pytest.mark.parametrize("units", TOO_LARGE)
def test_too_large_is_refused_without_a_pending_action(
    client: TestClient, db: Session, untracked: dict, flow: Any, units: int
) -> None:
    before = business_snapshot(db)
    chat = talk(client, flow(units))
    assert_refused(chat)
    assert business_snapshot(db) == before  # no pending row, sale, purchase, movement or audit event
    chat.send("yes")  # nothing is waiting, so a yes saves nothing
    assert business_snapshot(db) == before


@pytest.mark.parametrize("units", TOO_LARGE)
def test_a_stock_tracked_product_is_refused_too(client: TestClient, db: Session, tracked: dict, units: int) -> None:
    opening_stock(client, tracked["id"], 10_000)
    before = business_snapshot(db)
    for flow in (sale, purchase):
        assert_refused(talk(client, flow(units, "Salt")))
    assert business_snapshot(db) == before and stock(client, tracked["id"]) == 10_000


@FLOWS
def test_zero_is_refused_without_a_pending_action(
    client: TestClient, db: Session, untracked: dict, flow: Any
) -> None:
    before = business_snapshot(db)
    assert_refused(talk(client, flow(0)), "QUANTITY_NOT_POSITIVE")
    assert business_snapshot(db) == before


def test_a_too_large_answer_to_the_quantity_question_is_refused(
    client: TestClient, db: Session, untracked: dict
) -> None:
    before = business_snapshot(db)
    chat = talk(client, ["I bought Maggi for ₹200"])
    assert chat.reply == en.PURCHASE_ASK_QUANTITY
    chat.send(f"{LIMIT + 1} packets")
    chat.send("nothing")
    assert_refused(chat)
    assert business_snapshot(db) == before


@pytest.mark.parametrize("language", ["hi", "te"])
def test_the_refusal_is_in_the_chosen_language(client: TestClient, untracked: dict, language: str) -> None:
    chat = Chat(client)
    chat.send(sale(LIMIT + 1)[0], language=language)
    assert chat.reply == refusal(language, "QUANTITY_TOO_LARGE")
    assert chat.reply != refusal(language, "ANY_OTHER_CODE")  # its own text, not the general one


# --- the limit itself, and ordinary quantities, still work --------------------------------------


@pytest.mark.parametrize("units", [1, 3, LIMIT])
def test_a_valid_untracked_sale_is_saved(client: TestClient, db: Session, untracked: dict, units: int) -> None:
    chat = talk(client, sale(units))
    assert chat.action["preview"]["lines"][0]["quantity_milli"] == units * 1000
    assert rows(db, "SELECT COUNT(*) FROM transactions") == [(0,)]  # nothing before the yes
    chat.send("yes")
    assert rows(db, "SELECT total_paise, cash_paise FROM transactions") == [(20_000, 20_000)]
    assert rows(db, "SELECT product_id, quantity_milli, line_total_paise FROM sale_lines") == [
        (untracked["id"], units * 1000, 20_000)
    ]
    assert rows(db, "SELECT COUNT(*) FROM stock_movements") == [(0,)]
    assert rows(db, "SELECT action FROM audit_events WHERE entity_type = 'transaction' ORDER BY action") == [
        ("ledger.sale_recorded",),
        ("sale.lines_recorded",),
    ]


@pytest.mark.parametrize("units", [1, 3, LIMIT])
def test_a_valid_untracked_purchase_is_saved(client: TestClient, db: Session, untracked: dict, units: int) -> None:
    chat = talk(client, purchase(units))
    assert chat.last["pending_purchase"]["preview"]["lines"][0]["quantity_milli"] == units * 1000
    chat.send("yes")
    assert rows(db, "SELECT total_paise, paid_paise FROM purchases") == [(20_000, 0)]
    assert rows(db, "SELECT product_id, quantity_milli FROM purchase_lines") == [(untracked["id"], units * 1000)]
    assert rows(db, "SELECT COUNT(*) FROM stock_movements") == [(0,)]


def test_tracked_stock_still_moves_up_to_the_limit(client: TestClient, db: Session, tracked: dict) -> None:
    talk(client, [*purchase(LIMIT, "Salt"), "yes"])
    assert stock(client, tracked["id"]) == MAX_QUANTITY_MILLI
    talk(client, [*sale(LIMIT, "Salt"), "yes"])
    assert stock(client, tracked["id"]) == 0
    assert rows(db, "SELECT kind, quantity_delta_milli FROM stock_movements ORDER BY id") == [
        ("purchase", MAX_QUANTITY_MILLI),
        ("sale", -MAX_QUANTITY_MILLI),
    ]


# --- confirmation checks again ------------------------------------------------------------------


@FLOWS
@pytest.mark.parametrize("button", [False, True], ids=["typed-yes", "button"])
@pytest.mark.parametrize(
    ("units", "code"), [(LIMIT + 1, "QUANTITY_TOO_LARGE"), (10**26, "QUANTITY_TOO_LARGE"), (0, "QUANTITY_NOT_POSITIVE")]
)
def test_confirming_an_invalid_pending_action_saves_nothing(
    client: TestClient, db: Session, untracked: dict, flow: Any, button: bool, units: int, code: str
) -> None:
    """A preview stored before this check existed (or changed in the database) is refused at the yes."""
    chat = talk(client, flow(3))
    table, path = ("pending_actions", "actions") if flow is sale else ("pending_purchases", "purchase-actions")
    [(action_id, payload)] = rows(db, f"SELECT id, payload FROM {table}")
    payload = json.loads(payload)
    payload["lines"][0]["quantity_milli"] = units * 1000
    db.execute(text(f"UPDATE {table} SET payload = :p WHERE id = :i"), {"p": json.dumps(payload), "i": action_id})
    db.commit()
    before = business_snapshot(db)

    if button:
        response = client.post(f"/api/assistant/{path}/{action_id}/confirm")
        assert response.status_code < 500, response.text
        chat.refresh()
    else:
        chat.send("yes")
    assert_refused(chat, code)
    after = business_snapshot(db)
    assert {k: v for k, v in after.items() if k != table} == {k: v for k, v in before.items() if k != table}
    assert rows(db, f"SELECT status, error_code FROM {table}") == [("failed", code)]


# --- Business Brain -----------------------------------------------------------------------------


def test_repeated_absurd_quantities_never_break_business_brain(
    client: TestClient, db: Session, untracked: dict
) -> None:
    talk(client, [*sale(3), "yes"])
    urls = ("/api/business-brain/summary?period=day", "/api/business-brain/summary?period=week", "/api/business-brain/best-sellers")
    before = [client.get(url).json() for url in urls]
    saved = business_snapshot(db)
    # Eleven of these used to be saved, and adding them up overflowed SQLite's integers.
    for _ in range(12):
        talk(client, [*sale(900_000_000_000_000), "yes"])
        talk(client, [*purchase(900_000_000_000_000), "yes"])
    assert business_snapshot(db) == saved
    for url, expected in zip(urls, before, strict=True):
        response = client.get(url)
        assert response.status_code == 200, response.text
        assert response.json() == expected
    assert rows(db, "SELECT SUM(quantity_milli) FROM sale_lines") == [(3_000,)]


# --- the shared rule ----------------------------------------------------------------------------


def test_the_check_is_the_same_rule_as_the_forms() -> None:
    from pydantic import TypeAdapter, ValidationError

    form = TypeAdapter(QuantityMilli)
    for milli in (-1, 0, 1, 1000, MAX_QUANTITY_MILLI, MAX_QUANTITY_MILLI + 1, 10**30):
        try:
            form.validate_python(milli)
            allowed = True
        except ValidationError:
            allowed = False
        if allowed:
            require_quantity_in_range(milli, field="quantity_milli")
        else:
            with pytest.raises(DomainError):
                require_quantity_in_range(milli, field="quantity_milli")
