"""scripts/seed_demo.py: fills an empty shop through the app's services, and only an empty shop."""

from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.core.config import Settings
from scripts import seed_demo
from tests.api import register


def test_seed_fills_an_empty_shop_with_consistent_data(
    client: TestClient, migrated_settings: Settings, clock, capsys
) -> None:
    clock.now = datetime.now(timezone.utc)  # the script uses the real date; the reports must agree
    assert seed_demo.run(["--username", "owner1"], migrated_settings) == 0
    assert "4 customers, 6 products" in capsys.readouterr().out

    listed = client.get("/api/products").json()
    assert {p["name"] for p in listed} == {"Rice", "Sugar", "Maggi", "Toor Dal", "Sunflower Oil", "Milk"}
    assert all(p["stock_milli"] >= 0 for p in listed)  # stock never went below zero
    week = client.get("/api/business-brain/summary?period=week").json()
    assert week["sales"]["net_sales_paise"] > 0 and week["best_sellers"]["items"]
    assert week["outstanding"]["total_paise"] > 0
    smart = client.get("/api/smartstock/overview").json()
    assert smart["summary"]["tracked_products"] == 6
    assert any(p["stockout"]["state"] == "estimated" for p in smart["products"])  # 9 days of history
    assert client.get("/api/memory").status_code == 200

    # My Business Performance: five full months and this one, every cost known, profit and loss both shown.
    performance = client.get("/api/business-performance/monthly").json()
    months = performance["months"]
    assert len(months) == 6 and months[-1]["is_current"] and not any(m["is_current"] for m in months[:-1])
    assert all(m["profit_known"] and m["sales"]["net_sales_paise"] > 0 for m in months)
    full = months[:-1]
    assert {"profit", "loss"} <= {m["result"] for m in full}
    assert any(m["sales"]["reversal_count"] == 1 for m in full)
    for m in months:
        assert m["gross_profit_paise"] == m["sales"]["net_sales_paise"] - m["cost_of_goods_paise"]
        assert m["net_profit_paise"] == m["gross_profit_paise"] - m["expenses"]["total_paise"]
    assert performance["reasons"]

    # A second run refuses: the shop is no longer empty.
    assert seed_demo.run(["--username", "owner1"], migrated_settings) == 2


def test_seed_refuses_a_shop_with_data_and_an_unknown_user(client: TestClient, migrated_settings: Settings) -> None:
    register(client, "Ramesh", "Kumar")
    assert seed_demo.run(["--username", "owner1"], migrated_settings) == 2
    assert seed_demo.run(["--username", "nobody"], migrated_settings) == 2
    assert client.get("/api/products").json() == []
