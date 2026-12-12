"""Round 3 Module 1: stock movements (opening stock, adjustments, reversals, history)."""

import threading

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from tests.api import create_product, error_code, headers, new_key, opening_stock, post_adjustment, stock
from tests.api import new_shop


@pytest.fixture
def other_shop(client: TestClient) -> int:
    return new_shop(client, "Second Shop")


@pytest.fixture
def rice(client: TestClient) -> dict:
    return create_product(client, "Rice", "kg")


@pytest.fixture
def maggi(client: TestClient) -> dict:
    return create_product(client, "Maggi", "packet")


def movement_count(db: Session) -> int:
    try:
        return int(db.execute(text("SELECT COUNT(*) FROM stock_movements")).scalar_one())
    finally:
        db.rollback()


def test_opening_stock_preview_saves_nothing(client: TestClient, db: Session, rice: dict) -> None:
    response = client.post(
        "/api/inventory/adjustments/preview",
        json={"product_id": rice["id"], "kind": "opening", "quantity_milli": 25500},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["delta_milli"] == 25500
    assert (body["stock_before_milli"], body["stock_after_milli"]) == (0, 25500)
    assert movement_count(db) == 0
    assert stock(client, rice["id"]) == 0


def test_opening_stock_then_stock_is_the_sum_of_movements(client: TestClient, rice: dict) -> None:
    result = opening_stock(client, rice["id"], 25500)
    assert result["stock_milli"] == 25500
    assert result["replayed"] is False
    assert result["movement"]["kind"] == "opening"
    assert result["movement"]["stock_after_milli"] == 25500
    post_adjustment(client, product_id=rice["id"], kind="adjustment", delta_milli=-500, reason="spilled")
    assert stock(client, rice["id"]) == 25000


def test_opening_stock_only_once(client: TestClient, rice: dict) -> None:
    opening_stock(client, rice["id"], 1000)
    response = post_adjustment(client, product_id=rice["id"], kind="opening", quantity_milli=2000)
    assert response.status_code == 409
    assert error_code(response) == "OPENING_STOCK_EXISTS"


def test_adjustment_by_count_computes_the_change(client: TestClient, maggi: dict) -> None:
    opening_stock(client, maggi["id"], 12000)
    response = post_adjustment(client, product_id=maggi["id"], kind="adjustment", counted_milli=9000, reason="weekly count")
    assert response.status_code == 201, response.text
    movement = response.json()["movement"]
    assert movement["quantity_delta_milli"] == -3000
    assert movement["counted_milli"] == 9000
    assert stock(client, maggi["id"]) == 9000


def test_adjustment_to_the_same_count_is_refused(client: TestClient, maggi: dict) -> None:
    opening_stock(client, maggi["id"], 5000)
    response = post_adjustment(client, product_id=maggi["id"], kind="adjustment", counted_milli=5000, reason="count")
    assert response.status_code == 422
    assert error_code(response) == "ADJUSTMENT_NO_CHANGE"


def test_adjustment_needs_a_reason(client: TestClient, maggi: dict) -> None:
    for reason in (None, "   "):
        response = post_adjustment(client, product_id=maggi["id"], kind="adjustment", delta_milli=1000, reason=reason)
        assert response.status_code == 422
        assert error_code(response) == "ADJUSTMENT_REASON_REQUIRED"


def test_stock_never_goes_below_zero(client: TestClient, db: Session, maggi: dict) -> None:
    opening_stock(client, maggi["id"], 2000)
    response = post_adjustment(client, product_id=maggi["id"], kind="adjustment", delta_milli=-3000, reason="damaged")
    assert response.status_code == 422
    assert error_code(response) == "STOCK_WOULD_GO_NEGATIVE"
    assert response.json()["error"]["details"] == {"product_id": maggi["id"], "stock_milli": 2000, "stock_after_milli": -1000}
    assert movement_count(db) == 1
    assert stock(client, maggi["id"]) == 2000


def test_whole_unit_products_take_whole_quantities(client: TestClient, maggi: dict, rice: dict) -> None:
    response = post_adjustment(client, product_id=maggi["id"], kind="opening", quantity_milli=2500)
    assert response.status_code == 422
    assert error_code(response) == "QUANTITY_NOT_WHOLE"
    # Rice is sold by weight: 2.5 kg is fine.
    assert post_adjustment(client, product_id=rice["id"], kind="opening", quantity_milli=2500).status_code == 201


def test_untracked_and_inactive_products_have_no_stock_movements(client: TestClient) -> None:
    matches = create_product(client, "Matches", "box", track_stock=False)
    response = post_adjustment(client, product_id=matches["id"], kind="opening", quantity_milli=1000)
    assert error_code(response) == "STOCK_NOT_TRACKED"
    old = create_product(client, "Old soap", "piece")
    client.patch(f"/api/products/{old['id']}", json={"is_active": False})
    response = post_adjustment(client, product_id=old["id"], kind="opening", quantity_milli=1000)
    assert error_code(response) == "PRODUCT_INACTIVE"


@pytest.mark.parametrize(
    "body",
    [
        {"kind": "opening"},
        {"kind": "opening", "quantity_milli": 1000, "delta_milli": 5},
        {"kind": "opening", "quantity_milli": 0},
        {"kind": "adjustment", "reason": "x"},
        {"kind": "adjustment", "delta_milli": 1000, "counted_milli": 2000, "reason": "x"},
        {"kind": "adjustment", "delta_milli": 1.5, "reason": "x"},
        {"kind": "adjustment", "counted_milli": -1, "reason": "x"},
        {"kind": "purchase", "quantity_milli": 1000},
        {"kind": "opening", "quantity_milli": 1000, "note": "extra field"},
    ],
)
def test_malformed_adjustments_are_refused(client: TestClient, maggi: dict, body: dict) -> None:
    response = client.post("/api/inventory/adjustments/preview", json={"product_id": maggi["id"], **body})
    assert response.status_code == 422


def test_commit_requires_explicit_confirmation(client: TestClient, maggi: dict) -> None:
    body = {"product_id": maggi["id"], "kind": "opening", "quantity_milli": 1000, "idempotency_key": new_key()}
    assert client.post("/api/inventory/adjustments", json={**body, "confirmed": False}).status_code == 422
    assert client.post("/api/inventory/adjustments", json=body).status_code == 422
    assert stock(client, maggi["id"]) == 0


def test_a_retried_confirmation_changes_stock_once(client: TestClient, db: Session, maggi: dict) -> None:
    opening_stock(client, maggi["id"], 10000)
    key = new_key()
    body = {"product_id": maggi["id"], "kind": "adjustment", "delta_milli": -2000, "reason": "damaged"}
    first = post_adjustment(client, key=key, **body)
    second = post_adjustment(client, key=key, **body)
    assert first.status_code == 201 and second.status_code == 200
    assert second.json()["replayed"] is True
    assert second.json()["movement"]["id"] == first.json()["movement"]["id"]
    assert stock(client, maggi["id"]) == 8000
    assert movement_count(db) == 2


def test_a_reused_key_for_a_different_request_is_refused(client: TestClient, maggi: dict) -> None:
    opening_stock(client, maggi["id"], 10000)
    key = new_key()
    post_adjustment(client, key=key, product_id=maggi["id"], kind="adjustment", delta_milli=-2000, reason="damaged")
    response = post_adjustment(client, key=key, product_id=maggi["id"], kind="adjustment", delta_milli=-3000, reason="damaged")
    assert response.status_code == 409
    assert error_code(response) == "IDEMPOTENCY_KEY_REUSED"
    assert stock(client, maggi["id"]) == 8000


def test_a_count_replay_does_not_recompute_against_new_stock(client: TestClient, maggi: dict) -> None:
    opening_stock(client, maggi["id"], 10000)
    key = new_key()
    body = {"product_id": maggi["id"], "kind": "adjustment", "counted_milli": 7000, "reason": "count"}
    post_adjustment(client, key=key, **body)
    post_adjustment(client, product_id=maggi["id"], kind="adjustment", delta_milli=1000, reason="found a packet")
    replay = post_adjustment(client, key=key, **body)
    assert replay.status_code == 200 and replay.json()["replayed"] is True
    assert stock(client, maggi["id"]) == 8000


def test_concurrent_identical_confirmations_change_stock_once(client: TestClient, db: Session, maggi: dict) -> None:
    opening_stock(client, maggi["id"], 10000)
    key = new_key()
    body = {"product_id": maggi["id"], "kind": "adjustment", "delta_milli": -1000, "reason": "damaged"}
    statuses: list[int] = []

    def confirm() -> None:
        statuses.append(post_adjustment(client, key=key, **body).status_code)

    threads = [threading.Thread(target=confirm) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(statuses) == [200] * 7 + [201]
    assert stock(client, maggi["id"]) == 9000
    assert movement_count(db) == 2


def test_concurrent_removals_never_take_stock_below_zero(client: TestClient, maggi: dict) -> None:
    opening_stock(client, maggi["id"], 3000)
    statuses: list[int] = []

    def remove() -> None:
        statuses.append(
            post_adjustment(client, product_id=maggi["id"], kind="adjustment", delta_milli=-1000, reason="damaged").status_code
        )

    threads = [threading.Thread(target=remove) for _ in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(statuses) == [201] * 3 + [422] * 3
    assert stock(client, maggi["id"]) == 0


def test_reversal_undoes_a_movement_once(client: TestClient, maggi: dict) -> None:
    opening_stock(client, maggi["id"], 10000)
    adj = post_adjustment(client, product_id=maggi["id"], kind="adjustment", delta_milli=-4000, reason="damaged").json()
    movement_id = adj["movement"]["id"]

    preview = client.post(f"/api/inventory/movements/{movement_id}/reversal/preview", json={"reason": "not damaged"})
    assert preview.status_code == 200, preview.text
    assert (preview.json()["delta_milli"], preview.json()["stock_after_milli"]) == (4000, 10000)
    assert stock(client, maggi["id"]) == 6000

    key = new_key()
    body = {"reason": "not damaged", "confirmed": True, "idempotency_key": key}
    done = client.post(f"/api/inventory/movements/{movement_id}/reversal", json=body)
    assert done.status_code == 201, done.text
    assert done.json()["movement"]["reverses_id"] == movement_id
    assert client.post(f"/api/inventory/movements/{movement_id}/reversal", json=body).status_code == 200
    assert stock(client, maggi["id"]) == 10000

    again = client.post(
        f"/api/inventory/movements/{movement_id}/reversal",
        json={"reason": "again", "confirmed": True, "idempotency_key": new_key()},
    )
    assert again.status_code == 409
    assert error_code(again) == "ALREADY_REVERSED"


def test_a_reversal_cannot_be_reversed_or_take_stock_negative(client: TestClient, maggi: dict) -> None:
    opening = opening_stock(client, maggi["id"], 5000)["movement"]["id"]
    post_adjustment(client, product_id=maggi["id"], kind="adjustment", delta_milli=-4000, reason="damaged")
    # Undoing the opening 5 would leave −4.
    response = client.post(f"/api/inventory/movements/{opening}/reversal/preview", json={"reason": "typo"})
    assert error_code(response) == "STOCK_WOULD_GO_NEGATIVE"

    adj2 = post_adjustment(client, product_id=maggi["id"], kind="adjustment", delta_milli=2000, reason="found").json()
    rev = client.post(
        f"/api/inventory/movements/{adj2['movement']['id']}/reversal",
        json={"reason": "wrong", "confirmed": True, "idempotency_key": new_key()},
    ).json()
    response = client.post(f"/api/inventory/movements/{rev['movement']['id']}/reversal/preview", json={"reason": "x"})
    assert error_code(response) == "MOVEMENT_NOT_REVERSIBLE"
    response = client.post(f"/api/inventory/movements/{adj2['movement']['id']}/reversal/preview", json={"reason": " "})
    assert error_code(response) in {"ALREADY_REVERSED", "REVERSAL_REASON_REQUIRED"}


def test_movement_history_is_newest_first_with_running_stock(client: TestClient, maggi: dict) -> None:
    opening_stock(client, maggi["id"], 10000)
    adj = post_adjustment(client, product_id=maggi["id"], kind="adjustment", delta_milli=-3000, reason="damaged").json()
    client.post(
        f"/api/inventory/movements/{adj['movement']['id']}/reversal",
        json={"reason": "mistake", "confirmed": True, "idempotency_key": new_key()},
    )
    history = client.get(f"/api/products/{maggi['id']}/movements").json()
    assert history["stock_milli"] == 10000
    rows = [(m["kind"], m["quantity_delta_milli"], m["stock_after_milli"]) for m in history["movements"]]
    assert rows == [("reversal", 3000, 10000), ("adjustment", -3000, 7000), ("opening", 10000, 10000)]
    assert history["movements"][1]["reversed_by_id"] == history["movements"][0]["id"]


def test_every_stock_change_is_audited(client: TestClient, maggi: dict) -> None:
    opening = opening_stock(client, maggi["id"], 10000)["movement"]["id"]
    events = client.get(f"/api/audit-events?entity_type=stock_movement&entity_id={opening}").json()
    assert len(events) == 1
    assert events[0]["action"] == "stock.opening"
    assert events[0]["before"] == {"stock_milli": 0}
    assert events[0]["after"]["stock_milli"] == 10000
    # Since Module 4 the signed-in user is recorded as the actor (Module 1 had no users: None).
    assert events[0]["actor_user_id"] == client.get("/api/auth/me").json()["user_id"]


def test_stock_movements_are_append_only(client: TestClient, db: Session, maggi: dict) -> None:
    opening_stock(client, maggi["id"], 1000)
    for statement in (
        "UPDATE stock_movements SET quantity_delta_milli = 99000",
        "DELETE FROM stock_movements",
        "UPDATE audit_events SET action = 'x'",
        "DELETE FROM audit_events",
    ):
        with pytest.raises(IntegrityError, match="append-only"):
            db.execute(text(statement))
        db.rollback()
    assert stock(client, maggi["id"]) == 1000


def test_database_refuses_a_movement_for_another_shops_product(
    client: TestClient, db: Session, maggi: dict, other_shop: int
) -> None:
    with pytest.raises(IntegrityError, match="another shop"):
        db.execute(
            text(
                "INSERT INTO stock_movements (shop_id, product_id, kind, quantity_delta_milli, "
                "idempotency_key, created_at) VALUES (:shop, :product, 'opening', 1000, 'k-cross-shop', "
                "'2026-12-10 06:00:00')"
            ),
            {"shop": other_shop, "product": maggi["id"]},
        )
    db.rollback()
    with pytest.raises(IntegrityError, match="another shop"):
        db.execute(
            text(
                "INSERT INTO product_aliases (shop_id, product_id, alias, normalized, script, created_at) "
                "VALUES (:shop, :product, 'x', 'x', 'latin', '2026-12-10 06:00:00')"
            ),
            {"shop": other_shop, "product": maggi["id"]},
        )
    db.rollback()


def test_stock_is_invisible_and_unchangeable_across_shops(client: TestClient, maggi: dict, other_shop: int) -> None:
    movement = opening_stock(client, maggi["id"], 5000)["movement"]["id"]
    h = headers(other_shop)
    response = post_adjustment(client, shop=other_shop, product_id=maggi["id"], kind="adjustment", delta_milli=-1000, reason="x")
    assert response.status_code == 404
    assert error_code(response) == "PRODUCT_NOT_FOUND"
    response = client.post(f"/api/inventory/movements/{movement}/reversal/preview", json={"reason": "x"}, headers=h)
    assert response.status_code == 404
    assert error_code(response) == "MOVEMENT_NOT_FOUND"
    assert stock(client, maggi["id"]) == 5000


def test_the_same_key_in_two_shops_is_two_movements(client: TestClient, maggi: dict, other_shop: int) -> None:
    theirs = create_product(client, "Maggi", shop=other_shop)
    key = new_key()
    assert post_adjustment(client, key=key, product_id=maggi["id"], kind="opening", quantity_milli=1000).status_code == 201
    response = post_adjustment(client, shop=other_shop, key=key, product_id=theirs["id"], kind="opening", quantity_milli=2000)
    assert response.status_code == 201
    assert stock(client, theirs["id"], shop=other_shop) == 2000
