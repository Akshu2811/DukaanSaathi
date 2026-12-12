"""Round 3, Module 4: Round 2 writes (customers, aliases, sales, repayments, reversals, and the
chat confirmations that use them) are audited in the same transaction, with the signed-in user as
the actor. Replays, refusals and failures leave no audit event; a failed audit write saves nothing.
"""

import threading
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.modules.audit import service as audit_service
from tests.api import (
    error_code,
    headers,
    new_key,
    new_shop,
    post_repayment,
    post_reversal,
    post_sale,
    register,
    repay,
    sale,
    sign_in,
    transaction_count,
)
from tests.assistant_helpers import Chat


def events(client: TestClient, **query: Any) -> list[dict[str, Any]]:
    response = client.get("/api/audit-events", params={"limit": 200, **query})
    assert response.status_code == 200
    return list(reversed(response.json()))  # oldest first


def me(client: TestClient) -> int:
    return client.get("/api/auth/me").json()["user_id"]


def count(db: Session, table: str) -> int:
    value = db.execute(text(f"SELECT count(*) FROM {table}")).scalar_one()
    db.rollback()
    return int(value)


def test_sale_repayment_and_reversal_are_each_audited_once_with_the_actor(client: TestClient) -> None:
    ramesh = register(client, "Ramesh", "Kumar")
    s = sale(client, customer_id=ramesh["id"], total=50_000, cash=10_000)
    r = repay(client, customer_id=ramesh["id"], amount=5_000, method="upi")
    rev = post_reversal(client, r["transaction"]["id"] if "transaction" in r else r["id"], reason="wrong amount")
    assert rev.status_code == 201, rev.text
    found = events(client, entity_type="transaction")
    assert [e["action"] for e in found] == ["ledger.sale_recorded", "ledger.repayment_recorded", "ledger.reversal_recorded"]
    assert {e["actor_user_id"] for e in found} == {me(client)}
    sale_id = s["transaction"]["id"] if "transaction" in s else s["id"]
    assert found[0]["entity_id"] == sale_id
    assert found[0]["after"] == {"kind": "sale", "customer_id": ramesh["id"], "total_paise": 50_000,
                                 "cash_paise": 10_000, "credit_paise": 40_000, "balance_delta_paise": 40_000}
    assert found[1]["after"]["repayment_method"] == "upi" and found[1]["after"]["repayment_paise"] == 5_000
    assert found[2]["after"]["reason"] == "wrong amount" and found[2]["after"]["repayment_paise"] == -5_000


def test_a_replay_a_reused_key_and_a_refusal_add_no_audit_event(client: TestClient) -> None:
    ramesh = register(client, "Ramesh", "Kumar")
    key = new_key()
    assert post_sale(client, customer_id=ramesh["id"], total=1_000, cash=0, key=key).status_code == 201
    assert post_sale(client, customer_id=ramesh["id"], total=1_000, cash=0, key=key).status_code == 200  # replay
    reused = post_sale(client, customer_id=ramesh["id"], total=2_000, cash=0, key=key)
    assert reused.status_code == 409 and error_code(reused) == "IDEMPOTENCY_KEY_REUSED"
    too_much = post_repayment(client, customer_id=ramesh["id"], amount=99_999)
    assert error_code(too_much) == "REPAYMENT_EXCEEDS_BALANCE"
    assert [e["action"] for e in events(client, entity_type="transaction")] == ["ledger.sale_recorded"]


def test_customer_changes_are_audited_with_only_what_changed(client: TestClient) -> None:
    ramesh = register(client, "Ramesh", "Kumar", "9876543210")
    cid = ramesh["id"]
    assert client.patch(f"/api/customers/{cid}", json={"mobile": "9123456789"}).status_code == 200
    assert client.patch(f"/api/customers/{cid}", json={"mobile": "9123456789"}).status_code == 200  # no change
    alias = client.post(f"/api/customers/{cid}/aliases", json={"name_part": "first", "alias": "रमेश", "confirmed": True})
    assert alias.status_code == 201, alias.text
    assert client.delete(f"/api/customers/{cid}/aliases/{alias.json()['id']}").status_code == 204
    found = events(client, entity_type="customer", entity_id=cid)
    assert [e["action"] for e in found] == [
        "customer.created", "customer.updated", "customer.alias_added", "customer.alias_removed",
    ]
    assert found[0]["after"] == {"first_name": "Ramesh", "last_name": "Kumar", "mobile": "9876543210", "aliases": []}
    assert (found[1]["before"], found[1]["after"]) == ({"mobile": "9876543210"}, {"mobile": "9123456789"})
    assert found[3]["before"]["alias"] == "रमेश"  # the deleted alias is still on record
    assert {e["actor_user_id"] for e in found} == {me(client)}


def test_a_refused_customer_change_leaves_no_event(client: TestClient, db: Session) -> None:
    register(client, "Ramesh", "Kumar", "9876543210")
    duplicate = client.post("/api/customers", json={"first_name": "Suresh", "last_name": "Rao", "mobile": "9876543210"})
    assert duplicate.status_code == 409
    assert [e["action"] for e in events(client, entity_type="customer")] == ["customer.created"]
    assert count(db, "customers") == 1


def test_if_the_audit_write_fails_the_sale_is_not_saved(
    app: FastAPI, client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    ramesh = register(client, "Ramesh", "Kumar")
    before = (count(db, "transactions"), count(db, "audit_events"))

    def broken(*_a: Any, **_k: Any) -> None:
        raise RuntimeError("audit storage unavailable")

    monkeypatch.setattr(audit_service, "record", broken)
    with pytest.raises(RuntimeError, match="audit storage unavailable"):
        post_sale(client, customer_id=ramesh["id"], total=1_000, cash=0)
    assert (count(db, "transactions"), count(db, "audit_events")) == before


def test_concurrent_duplicate_submissions_save_and_audit_once(app: FastAPI, client: TestClient, db: Session) -> None:
    ramesh = register(client, "Ramesh", "Kumar")
    key = new_key()
    barrier = threading.Barrier(10)
    codes: list[int] = []

    def submit() -> None:
        with TestClient(app) as c:
            sign_in(c)
            barrier.wait()
            codes.append(post_sale(c, customer_id=ramesh["id"], total=1_000, cash=0, key=key).status_code)

    threads = [threading.Thread(target=submit) for _ in range(10)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(codes) == [200] * 9 + [201]
    assert transaction_count(client) == 1
    assert len(events(client, entity_type="transaction")) == 1


def test_chat_confirmations_are_audited_and_cancelling_is_not(client: TestClient) -> None:
    ramesh = register(client, "Ramesh", "Kumar")
    chat = Chat(client)
    chat.send("Ramesh took goods worth 500 on credit")
    chat.send("no")  # cancelled: nothing saved, nothing audited
    assert events(client, entity_type="transaction") == []
    chat.send("Ramesh took goods worth 500 on credit")
    chat.send("yes")
    found = events(client, entity_type="transaction")
    assert [e["action"] for e in found] == ["ledger.sale_recorded"]
    assert found[0]["after"]["customer_id"] == ramesh["id"] and found[0]["actor_user_id"] == me(client)


def test_a_customer_registered_in_the_chat_is_audited(client: TestClient) -> None:
    chat = Chat(client)
    chat.send("register customer Sita Devi")
    chat.send("yes")
    created = events(client, entity_type="customer")
    assert [e["action"] for e in created] == ["customer.created"]
    assert created[0]["after"]["first_name"] == "Sita" and created[0]["actor_user_id"] == me(client)


def test_each_shop_sees_only_its_own_events_with_its_own_actor(client: TestClient) -> None:
    other = new_shop(client)
    register(client, "Ramesh", "Kumar")
    register(client, "Ramesh", "Kumar", shop=other)
    mine = events(client)
    theirs = client.get("/api/audit-events", headers=headers(other)).json()
    assert len(mine) == 1 and len(theirs) == 1
    assert mine[0]["actor_user_id"] != theirs[0]["actor_user_id"]
    assert mine[0]["entity_id"] != theirs[0]["entity_id"]
