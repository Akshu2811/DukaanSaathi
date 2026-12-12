"""Migration 0009 only adds `expenses`: every row of an existing 0008 database survives unchanged,
no existing table's schema changes, and a downgrade is refused once expenses exist."""

from pathlib import Path

import pytest
from alembic import command
from sqlalchemy import inspect, text

from app.core.db import create_db_engine
from tests.conftest import alembic_config, make_settings
from tests.test_migration_0006 import NOW
from tests.test_migration_0007 import _seed_0006
from tests.test_migration_0008 import TABLES_0007

TABLES_0008 = (*TABLES_0007, "pending_purchases")


def _snapshot(conn) -> dict:  # type: ignore[no-untyped-def]
    return {t: conn.execute(text(f"SELECT * FROM {t} ORDER BY id")).all() for t in TABLES_0008}


def _schemas(conn) -> list:  # type: ignore[no-untyped-def]
    return conn.execute(
        text("SELECT type, name, tbl_name, sql FROM sqlite_master WHERE tbl_name != 'expenses' "
             "AND name != 'alembic_version' ORDER BY type, name")
    ).all()  # fmt: skip


def _expense(conn) -> None:  # type: ignore[no-untyped-def]
    conn.execute(
        text("INSERT INTO expenses (shop_id, kind, category, amount_paise, paid_method, spent_on, idempotency_key, "
             "created_at) VALUES (1, 'expense', 'rent', 500000, 'cash', '2026-11-28', 'e1', :now)"),
        {"now": NOW},
    )  # fmt: skip


def test_upgrade_from_0008_keeps_every_row_and_every_schema(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    config = alembic_config(settings.database_url)
    command.upgrade(config, "0008_pending_purchases")
    engine = create_db_engine(settings.database_url)
    with engine.begin() as conn:
        _seed_0006(conn)
        before, schemas = _snapshot(conn), _schemas(conn)
    command.upgrade(config, "0009_expenses")
    with engine.begin() as conn:
        assert _snapshot(conn) == before
        assert _schemas(conn) == schemas  # nothing existing was rebuilt or altered
        assert "expenses" in inspect(conn).get_table_names()
        triggers = {r[0] for r in conn.execute(text("SELECT name FROM sqlite_master WHERE type = 'trigger'"))}
        assert {"trg_expenses_no_update", "trg_expenses_no_delete", "trg_expenses_same_shop"} <= triggers
        assert conn.execute(text("PRAGMA foreign_key_check")).all() == []
        _expense(conn)
    engine.dispose()


def test_downgrade_is_refused_while_expenses_exist(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    config = alembic_config(settings.database_url)
    command.upgrade(config, "head")
    command.downgrade(config, "0008_pending_purchases")  # empty: allowed
    command.upgrade(config, "head")
    engine = create_db_engine(settings.database_url)
    with engine.begin() as conn:
        _expense(conn)
    engine.dispose()
    with pytest.raises(RuntimeError, match="Refusing to downgrade 0009"):
        command.downgrade(config, "0008_pending_purchases")


def test_a_reversal_must_belong_to_the_same_shop(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    command.upgrade(alembic_config(settings.database_url), "head")
    engine = create_db_engine(settings.database_url)
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO shops (id, name, created_at) VALUES (2, 'Second', :now)"), {"now": NOW})
        _expense(conn)
    with pytest.raises(Exception, match="another shop"), engine.begin() as conn:
        conn.execute(
            text("INSERT INTO expenses (shop_id, kind, category, amount_paise, paid_method, spent_on, reverses_id, "
                 "reason, idempotency_key, created_at) VALUES (2, 'reversal', 'rent', -500000, 'cash', '2026-11-28', "
                 "1, 'x', 'r1', :now)"),
            {"now": NOW},
        )  # fmt: skip
    engine.dispose()
