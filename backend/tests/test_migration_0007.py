"""Migration 0007 only adds tables: every row of an existing 0006 database survives unchanged,
and a downgrade is refused once purchases or sale lines exist."""

from pathlib import Path

import pytest
from alembic import command
from sqlalchemy import inspect, text

from app.core.db import create_db_engine
from tests.conftest import alembic_config, make_settings
from tests.test_migration_0006 import NOW, _seed_0005

TABLES_0006 = ("shops", "customers", "customer_aliases", "transactions", "conversations", "conversation_turns",
               "pending_actions", "products", "product_aliases", "stock_movements", "audit_events")  # fmt: skip
NEW_TABLES = {"purchases", "purchase_lines", "sale_lines"}


def _seed_0006(conn) -> None:  # type: ignore[no-untyped-def]
    _seed_0005(conn)
    conn.execute(
        text("INSERT INTO products (id, shop_id, name, name_key, unit, whole_units_only, track_stock, is_active, "
             "created_at, updated_at) VALUES (1, 1, 'Rice', 'rice', 'kg', 0, 1, 1, :now, :now)"),
        {"now": NOW},
    )  # fmt: skip
    conn.execute(
        text("INSERT INTO stock_movements (shop_id, product_id, kind, quantity_delta_milli, idempotency_key, "
             "created_at) VALUES (1, 1, 'opening', 5000, 'k-open', :now)"),
        {"now": NOW},
    )  # fmt: skip


def _snapshot(conn) -> dict:  # type: ignore[no-untyped-def]
    return {t: conn.execute(text(f"SELECT * FROM {t} ORDER BY id")).all() for t in TABLES_0006}


def test_upgrade_from_0006_keeps_every_row_and_adds_the_new_tables(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    config = alembic_config(settings.database_url)
    command.upgrade(config, "0006_products_inventory_audit")
    engine = create_db_engine(settings.database_url)
    with engine.begin() as conn:
        _seed_0006(conn)
        before = _snapshot(conn)
    command.upgrade(config, "head")
    with engine.connect() as conn:
        assert _snapshot(conn) == before
        assert NEW_TABLES <= set(inspect(conn).get_table_names())
        triggers = {r[0] for r in conn.execute(text("SELECT name FROM sqlite_master WHERE type = 'trigger'"))}
        for table in NEW_TABLES:
            assert {f"trg_{table}_no_update", f"trg_{table}_no_delete"} <= triggers
        assert {"trg_purchase_lines_same_shop", "trg_sale_lines_same_shop"} <= triggers
        assert conn.execute(text("PRAGMA foreign_key_check")).all() == []
    engine.dispose()


def test_downgrade_of_an_empty_0007_restores_0006(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    config = alembic_config(settings.database_url)
    command.upgrade(config, "head")
    command.downgrade(config, "0006_products_inventory_audit")
    engine = create_db_engine(settings.database_url)
    with engine.connect() as conn:
        assert not NEW_TABLES & set(inspect(conn).get_table_names())
    engine.dispose()
    command.upgrade(config, "head")


def test_downgrade_is_refused_while_purchases_exist(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    config = alembic_config(settings.database_url)
    command.upgrade(config, "head")
    engine = create_db_engine(settings.database_url)
    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO purchases (shop_id, kind, purchased_on, total_paise, paid_paise, payment_status, "
                 "idempotency_key, created_at) VALUES (1, 'purchase', '2026-11-28', 5000, 0, 'unpaid', 'k1', :now)"),
            {"now": NOW},
        )  # fmt: skip
    with pytest.raises(RuntimeError, match="Refusing to downgrade 0007"):
        command.downgrade(config, "0006_products_inventory_audit")
    with engine.connect() as conn:
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "0007_purchases_sale_lines"
    engine.dispose()


def test_payment_status_must_match_the_amounts(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    command.upgrade(alembic_config(settings.database_url), "head")
    engine = create_db_engine(settings.database_url)
    with pytest.raises(Exception, match="CHECK constraint failed"):
        with engine.begin() as conn:
            conn.execute(
                text("INSERT INTO purchases (shop_id, kind, purchased_on, total_paise, paid_paise, paid_method, "
                     "payment_status, idempotency_key, created_at) "
                     "VALUES (1, 'purchase', '2026-11-28', 5000, 1000, 'cash', 'paid', 'k1', :now)"),
                {"now": NOW},
            )  # fmt: skip
    engine.dispose()
