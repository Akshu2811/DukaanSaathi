"""Migration 0010 only adds `pending_expenses` and one trigger on the Round 3 `pending_purchases`
table: every row of an existing 0009 database survives unchanged, the Round 2 `pending_actions`
table keeps its exact schema, `pending_purchases` keeps its table definition (only a trigger is
added), a sale preview waiting during the upgrade can still be confirmed, and a downgrade is
refused once pending expenses exist."""

from datetime import UTC, datetime
from pathlib import Path

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.db import create_db_engine
from app.main import create_app
from tests.api import forget_test_users, sign_in
from tests.assistant_helpers import Chat
from tests.conftest import FakeClock, alembic_config, make_settings
from tests.test_migration_0007 import _seed_0006
from tests.test_migration_0009 import TABLES_0008, _expense

TABLES_0009 = (*TABLES_0008, "expenses")


def _snapshot(conn) -> dict:  # type: ignore[no-untyped-def]
    return {t: conn.execute(text(f"SELECT * FROM {t} ORDER BY id")).all() for t in TABLES_0009}


def _objects(conn, table: str) -> list:  # type: ignore[no-untyped-def]
    return conn.execute(
        text("SELECT type, name, sql FROM sqlite_master WHERE tbl_name = :t ORDER BY type, name"), {"t": table}
    ).all()


def test_upgrade_from_0009_keeps_every_row_and_the_existing_tables(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    config = alembic_config(settings.database_url)
    command.upgrade(config, "0009_expenses")
    engine = create_db_engine(settings.database_url)
    with engine.begin() as conn:
        _seed_0006(conn)
        _expense(conn)
        before = _snapshot(conn)
        actions_schema = _objects(conn, "pending_actions")
        purchases_schema = _objects(conn, "pending_purchases")
    command.upgrade(config, "0010_pending_expenses")
    with engine.connect() as conn:
        assert _snapshot(conn) == before
        assert _objects(conn, "pending_actions") == actions_schema  # Round 2 table untouched
        added = set(_objects(conn, "pending_purchases")) - set(purchases_schema)
        assert set(purchases_schema) <= set(_objects(conn, "pending_purchases"))  # nothing removed or altered
        assert [(kind, name) for kind, name, _ in added] == [("trigger", "trg_pending_purchases_no_open_expense")]
        triggers = {r[0] for r in conn.execute(text("SELECT name FROM sqlite_master WHERE type = 'trigger'"))}
        assert {"trg_pending_expenses_one_open_preview", "trg_pending_expenses_same_shop"} <= triggers
        assert conn.execute(text("PRAGMA foreign_key_check")).all() == []
    engine.dispose()


def test_a_sale_preview_waiting_during_the_upgrade_can_still_be_confirmed(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    config = alembic_config(settings.database_url)
    command.upgrade(config, "head")
    app = create_app(settings)
    app.state.clock = FakeClock(datetime(2026, 11, 28, 6, 0, tzinfo=UTC))
    with TestClient(app) as client:
        sign_in(client)
        chat = Chat(client)
        chat.send("cash sale of 120")
        action_id = chat.action_id
    # Back to 0009 (pending_expenses is empty, so allowed) with the sale preview still waiting.
    forget_test_users(settings.database_url)  # 0011's downgrade refuses while users exist
    command.downgrade(config, "0009_expenses")
    engine = create_db_engine(settings.database_url)
    with engine.connect() as conn:
        assert conn.execute(text("SELECT status FROM pending_actions WHERE id = :i"), {"i": action_id}).scalar_one() == "pending"
    engine.dispose()
    command.upgrade(config, "head")
    app = create_app(settings)
    app.state.clock = FakeClock(datetime(2026, 11, 28, 6, 1, tzinfo=UTC))
    with TestClient(app) as client:
        sign_in(client)
        r = client.post(f"/api/assistant/actions/{action_id}/confirm")
        assert r.status_code == 200, r.text
        assert r.json()["transaction"]["total_paise"] == 12_000


def test_downgrade_is_refused_while_pending_expenses_exist(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    config = alembic_config(settings.database_url)
    command.upgrade(config, "head")
    command.downgrade(config, "0009_expenses")  # empty: allowed
    engine = create_db_engine(settings.database_url)
    with engine.connect() as conn:
        names = {r[0] for r in conn.execute(text("SELECT name FROM sqlite_master"))}
    assert "pending_expenses" not in names and "trg_pending_purchases_no_open_expense" not in names
    engine.dispose()
    command.upgrade(config, "head")
    app = create_app(settings)
    app.state.clock = FakeClock(datetime(2026, 11, 28, 6, 0, tzinfo=UTC))
    with TestClient(app) as client:
        sign_in(client)
        Chat(client).send("rent expense 8000 cash")
    forget_test_users(settings.database_url)  # so 0011 steps down and 0010 is the one refusing
    with pytest.raises(RuntimeError, match="Refusing to downgrade 0010"):
        command.downgrade(config, "0009_expenses")
