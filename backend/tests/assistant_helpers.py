"""Helpers for driving the assistant API in tests."""

from typing import Any

from fastapi.testclient import TestClient
from tests.api import headers as api_headers


class Chat:
    def __init__(self, client: TestClient, shop: int | None = None) -> None:
        self.client = client
        self.headers = api_headers(shop)
        response = client.post("/api/assistant/conversations", headers=self.headers)
        assert response.status_code == 201, response.text
        self.id = response.json()["id"]
        self.last: dict[str, Any] = response.json()

    def send(self, text: str, expect: int = 200, language: str | None = None) -> dict[str, Any]:
        body: dict[str, Any] = {"text": text}
        if language is not None:
            body["language_override"] = language
        response = self.client.post(
            f"/api/assistant/conversations/{self.id}/messages", json=body, headers=self.headers
        )
        assert response.status_code == expect, response.text
        body = response.json()
        if expect == 200:
            self.last = body["conversation"]
        return body

    def select(self, kind: str, customer_id: int, offer_id: str | None = None, expect: int = 200) -> dict[str, Any]:
        offer_id = offer_id or self.last["offer"]["offer_id"]
        response = self.client.post(
            f"/api/assistant/conversations/{self.id}/messages",
            json={"selection": {"offer_id": offer_id, "type": kind, "customer_id": customer_id}},
            headers=self.headers,
        )
        assert response.status_code == expect, response.text
        body = response.json()
        if expect == 200:
            self.last = body["conversation"]
        return body

    def confirm(self, action_id: int | None = None, expect: int = 200) -> dict[str, Any]:
        action_id = action_id or self.action_id
        response = self.client.post(f"/api/assistant/actions/{action_id}/confirm", headers=self.headers)
        assert response.status_code == expect, response.text
        return response.json()

    def cancel(self, action_id: int | None = None, expect: int = 200) -> dict[str, Any]:
        action_id = action_id or self.action_id
        response = self.client.post(f"/api/assistant/actions/{action_id}/cancel", headers=self.headers)
        assert response.status_code == expect, response.text
        return response.json()

    def refresh(self) -> dict[str, Any]:
        self.last = self.client.get(f"/api/assistant/conversations/{self.id}", headers=self.headers).json()
        return self.last

    @property
    def action(self) -> dict[str, Any] | None:
        return self.last["pending_action"]

    @property
    def action_id(self) -> int:
        assert self.action is not None, self.reply
        return self.action["id"]

    @property
    def reply(self) -> str:
        """All assistant messages produced by the most recent turn."""
        turns = self.last["turns"]
        out: list[str] = []
        for turn in reversed(turns):
            if turn["role"] == "user":
                break
            out.append(turn["text"])
        return "\n".join(reversed(out))

    @property
    def step(self) -> str:
        return self.last["step"]


def register_with_aliases(
    client: TestClient,
    first: str,
    last: str,
    mobile: str | None = None,
    aliases: list[tuple[str, str]] | None = None,
) -> dict[str, Any]:
    """Register a customer (canonical English name) and add verified aliases [(part, spelling)]."""
    response = client.post("/api/customers", json={"first_name": first, "last_name": last, "mobile": mobile})
    assert response.status_code == 201, response.text
    customer = response.json()["customer"]
    for part, spelling in aliases or []:
        added = client.post(
            f"/api/customers/{customer['id']}/aliases",
            json={"name_part": part, "alias": spelling, "confirmed": True},
        )
        assert added.status_code == 201, added.text
    return customer


def credit_sale(client: TestClient, customer_id: int, rupees: int) -> None:
    """Give a customer an outstanding balance through the Phase 1 API."""
    import uuid

    response = client.post(
        "/api/ledger/sales",
        json={
            "customer_id": customer_id,
            "total_paise": rupees * 100,
            "cash_paise": 0,
            "identity_confirmed": True,
            "confirmed": True,
            "idempotency_key": uuid.uuid4().hex,
        },
    )
    assert response.status_code == 201, response.text


def ledger_count(client: TestClient, shop: int | None = None) -> int:
    headers = api_headers(shop)
    return len(client.get("/api/ledger/transactions?limit=200", headers=headers).json())


BUSINESS_TABLES = (
    "shops", "customers", "customer_aliases", "transactions", "pending_actions",
    # Round 3 Module 1
    "products", "product_aliases", "stock_movements", "audit_events",
    # Round 3 Module 2 (and chat purchases, migration 0008)
    "purchases", "purchase_lines", "sale_lines", "pending_purchases",
    # Round 3 Module 3
    "expenses", "pending_expenses",
)  # fmt: skip


def business_snapshot(db: Any) -> dict[str, list[tuple[Any, ...]]]:
    """Every row of every business table (not the conversation tables), for proving that a
    read-only question changed nothing. Ends the session's transaction (BEGIN IMMEDIATE)."""
    from sqlalchemy import text

    try:
        return {
            table: [tuple(row) for row in db.execute(text(f"SELECT * FROM {table} ORDER BY id"))]
            for table in BUSINESS_TABLES
        }
    finally:
        db.rollback()


def legacy_product_alias(db: Any, product_id: int, alias: str, shop_id: int = 1) -> None:
    """Insert a product alias straight into the database, as data saved before Day 2 could be:
    since the Shop-specific Memory decision the alias API refuses an alias another product has,
    but older databases may still hold two products with one alias. Ends the transaction."""
    from datetime import UTC, datetime

    from app.modules.customers.transliterate import LANGUAGE_FOR_SCRIPT, detect_script
    from app.modules.products.models import ProductAlias
    from app.modules.products.normalize import product_key

    script = detect_script(alias)
    try:
        db.add(ProductAlias(
            shop_id=shop_id, product_id=product_id, alias=alias, normalized=product_key(alias), script=script,
            language=LANGUAGE_FOR_SCRIPT.get(script), created_at=datetime.now(UTC),
        ))
        db.commit()
    finally:
        db.rollback()
