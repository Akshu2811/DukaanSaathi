"""scripts/seed_demo_history.py: history through the services, for a shop that may already have data."""

from datetime import UTC, datetime

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.modules.inventory.models import StockMovement
from app.modules.ledger.models import LedgerTransaction
from scripts import seed_demo_history
from tests.api import register


def _rows(db: Session) -> tuple[int, int]:
    counts = (db.scalar(select(func.count()).select_from(m)) or 0 for m in (LedgerTransaction, StockMovement))
    result = tuple(counts)
    db.rollback()
    return result  # type: ignore[return-value]


def test_history_keeps_existing_data_and_a_second_run_adds_nothing(
    client: TestClient, db: Session, migrated_settings: Settings, clock, capsys
) -> None:
    clock.now = datetime.now(UTC)  # the script uses this date; the reports must agree
    existing = register(client, "Ramesh", "Kumar")  # the shop's own customer: reused, not duplicated
    argv = ["--shop-id", "1", "--profile", "busy"]

    assert seed_demo_history.run([*argv, "--dry-run"], migrated_settings, now=clock.now) == 0
    assert _rows(db) == (0, 0)  # a dry run writes nothing
    assert "Dry run" in capsys.readouterr().out

    assert seed_demo_history.run(argv, migrated_settings, now=clock.now) == 0
    first = _rows(db)
    assert seed_demo_history.run(argv, migrated_settings, now=clock.now) == 0
    assert _rows(db) == first  # every write replayed
    assert "0 new" in capsys.readouterr().out

    people = client.get("/api/customers").json()
    assert len(people) == 28 and sum(p["first_name"] == "Ramesh" for p in people) == 1
    assert any(p["id"] == existing["id"] for p in people)
    assert all(p["balance_paise"] >= 0 for p in people)
    owed = client.get("/api/reports/outstanding?limit=100").json()
    assert sum(o["balance_paise"] for o in owed) == sum(p["balance_paise"] for p in people) > 0

    listed = client.get("/api/products").json()
    assert len(listed) == 28 and all(p["stock_milli"] >= 0 for p in listed)
    low = client.get("/api/products/low-stock").json()
    assert 5 <= len(low) <= 8
    smart = client.get("/api/smartstock/overview").json()
    assert smart["summary"]["reorder_recommended"] == len(low)
    assert smart["summary"]["with_stockout_estimate"] > 0
    week = client.get("/api/business-brain/summary?period=week").json()
    assert week["sales"]["net_sales_paise"] > 0 and week["best_sellers"]["items"]
    assert len(client.get("/api/purchases").json()) == 18
    assert len(client.get("/api/expenses").json()) == 13


def test_history_leaves_the_shops_own_product_alone_and_refuses_an_unknown_shop(
    client: TestClient, migrated_settings: Settings, clock
) -> None:
    clock.now = datetime.now(UTC)
    sugar = client.post("/api/products", json={"name": "Sugar", "unit": "kg", "low_stock_threshold_milli": 5000}).json()
    assert seed_demo_history.run(["--shop-id", "1", "--profile", "steady"], migrated_settings, now=clock.now) == 0
    assert client.get(f"/api/products/{sugar['id']}").json()["stock_milli"] == 0  # never touched
    assert seed_demo_history.run(["--shop-id", "99", "--profile", "steady"], migrated_settings, now=clock.now) == 2
