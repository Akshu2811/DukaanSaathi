"""Migration 0006 only adds tables: every row of an existing 0005 database survives unchanged,
and a downgrade is refused once products, stock or audit rows exist."""

from pathlib import Path

import pytest
from alembic import command
from sqlalchemy import inspect, text

from app.core.db import create_db_engine
from tests.conftest import alembic_config, make_settings

NOW = "2026-11-28 06:00:00"
EXISTING_TABLES = ("shops", "customers", "customer_aliases", "transactions", "conversations",
                   "conversation_turns", "pending_actions")  # fmt: skip


def _seed_0005(conn) -> None:  # type: ignore[no-untyped-def]
    conn.execute(
        text(
            "INSERT INTO customers (id, shop_id, first_name, last_name, first_name_key, last_name_key, "
            "mobile, is_active, created_at) VALUES (1, 1, 'Ramesh', 'Kumar', 'ramesh', 'kumar', NULL, 1, :now)"
        ),
        {"now": NOW},
    )
    conn.execute(
        text(
            "INSERT INTO customer_aliases (shop_id, customer_id, name_part, alias, normalized, script, "
            "language, verified_at, created_at) VALUES (1, 1, 'first', 'రమేష్', 'రమేష్', 'telugu', 'te', :now, :now)"
        ),
        {"now": NOW},
    )
    conn.execute(
        text(
            "INSERT INTO transactions (id, shop_id, customer_id, kind, total_paise, cash_paise, upi_paise, "
            "credit_paise, repayment_paise, repayment_method, balance_delta_paise, idempotency_key, "
            "occurred_at, created_at) VALUES "
            "(1, 1, 1, 'sale', 50000, 10000, 10000, 30000, 0, NULL, 30000, 'k-sale-1', :now, :now), "
            "(2, 1, 1, 'repayment', 0, 0, 0, 0, 10000, 'upi', -10000, 'k-pay-1', :now, :now)"
        ),
        {"now": NOW},
    )


def _snapshot(conn) -> dict:  # type: ignore[no-untyped-def]
    return {t: conn.execute(text(f"SELECT * FROM {t} ORDER BY id")).all() for t in EXISTING_TABLES}


def test_upgrade_from_0005_keeps_every_row_and_adds_the_new_tables(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    config = alembic_config(settings.database_url)
    command.upgrade(config, "0005_upi_payments")
    engine = create_db_engine(settings.database_url)
    with engine.begin() as conn:
        _seed_0005(conn)
        before = _snapshot(conn)

    command.upgrade(config, "head")

    with engine.connect() as conn:
        assert _snapshot(conn) == before
        tables = set(inspect(conn).get_table_names())
        assert {"products", "product_aliases", "stock_movements", "audit_events"} <= tables
        triggers = {r[0] for r in conn.execute(text("SELECT name FROM sqlite_master WHERE type = 'trigger'"))}
        assert {
            "trg_transactions_no_update", "trg_transactions_no_delete",
            "trg_stock_movements_no_update", "trg_stock_movements_no_delete",
            "trg_audit_events_no_update", "trg_audit_events_no_delete",
            "trg_stock_movements_same_shop", "trg_product_aliases_same_shop",
        } <= triggers  # fmt: skip
        assert conn.execute(text("PRAGMA foreign_key_check")).all() == []
    engine.dispose()


def test_downgrade_of_an_empty_0006_restores_0005(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    config = alembic_config(settings.database_url)
    command.upgrade(config, "head")
    command.downgrade(config, "0005_upi_payments")
    engine = create_db_engine(settings.database_url)
    with engine.connect() as conn:
        tables = set(inspect(conn).get_table_names())
        assert not {"products", "product_aliases", "stock_movements", "audit_events"} & tables
        triggers = {r[0] for r in conn.execute(text("SELECT name FROM sqlite_master WHERE type = 'trigger'"))}
        assert not any("stock_movements" in t or "audit_events" in t for t in triggers)
    engine.dispose()
    command.upgrade(config, "head")  # and back up again


def test_downgrade_is_refused_while_products_exist(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    config = alembic_config(settings.database_url)
    command.upgrade(config, "head")
    engine = create_db_engine(settings.database_url)
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO products (shop_id, name, name_key, unit, whole_units_only, track_stock, "
                "is_active, created_at, updated_at) VALUES (1, 'Rice', 'rice', 'kg', 0, 1, 1, :now, :now)"
            ),
            {"now": NOW},
        )
    with pytest.raises(RuntimeError, match="Refusing to downgrade 0006"):
        command.downgrade(config, "0005_upi_payments")
    with engine.connect() as conn:
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "0006_products_inventory_audit"
        assert conn.execute(text("SELECT name FROM products")).scalar_one() == "Rice"
    engine.dispose()
