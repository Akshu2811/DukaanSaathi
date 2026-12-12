"""Migration 0008 only adds `pending_purchases`: every row of an existing 0007 database survives
unchanged, the Round 2 `pending_actions` table keeps its exact schema, a sale preview that was
waiting during the upgrade can still be confirmed afterwards, and a downgrade is refused once
pending purchases exist."""

from datetime import UTC, datetime
from pathlib import Path

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import inspect, text

from app.core.db import create_db_engine
from app.main import create_app
from tests.api import forget_test_users, sign_in
from tests.assistant_helpers import Chat, register_with_aliases
from tests.conftest import FakeClock, alembic_config, make_settings
from tests.test_migration_0006 import NOW
from tests.test_migration_0007 import TABLES_0006, _seed_0006

TABLES_0007 = (*TABLES_0006, "purchases", "purchase_lines", "sale_lines")


def _snapshot(conn) -> dict:  # type: ignore[no-untyped-def]
    return {t: conn.execute(text(f"SELECT * FROM {t} ORDER BY id")).all() for t in TABLES_0007}


def _schema(conn, name: str) -> list:  # type: ignore[no-untyped-def]
    return conn.execute(
        text("SELECT type, name, sql FROM sqlite_master WHERE tbl_name = :n ORDER BY type, name"), {"n": name}
    ).all()


def test_upgrade_from_0007_keeps_every_row_and_the_round_2_table(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    config = alembic_config(settings.database_url)
    command.upgrade(config, "0007_purchases_sale_lines")
    engine = create_db_engine(settings.database_url)
    with engine.begin() as conn:
        _seed_0006(conn)
        conn.execute(
            text("INSERT INTO purchases (shop_id, kind, purchased_on, total_paise, paid_paise, payment_status, "
                 "idempotency_key, created_at) VALUES (1, 'purchase', '2026-11-28', 5000, 0, 'unpaid', 'k1', :now)"),
            {"now": NOW},
        )  # fmt: skip
        before = _snapshot(conn)
        pending_actions_schema = _schema(conn, "pending_actions")
    command.upgrade(config, "head")
    with engine.connect() as conn:
        assert _snapshot(conn) == before
        assert _schema(conn, "pending_actions") == pending_actions_schema  # not rebuilt or altered
        assert "pending_purchases" in inspect(conn).get_table_names()
        triggers = {r[0] for r in conn.execute(text("SELECT name FROM sqlite_master WHERE type = 'trigger'"))}
        assert {"trg_pending_purchases_one_open_preview", "trg_pending_purchases_same_shop"} <= triggers
        indexes = {i["name"] for i in inspect(conn).get_indexes("pending_purchases")}
        assert "uq_pending_purchases_one_live" in indexes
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
        ramesh = register_with_aliases(client, "Ramesh", "Kumar")
        chat = Chat(client)
        chat.send("Ramesh took goods worth 500 on credit")
        action_id = chat.action_id

    # Back to 0007 (pending_purchases is empty, so allowed), with the sale preview still waiting.
    forget_test_users(settings.database_url)  # 0011's downgrade refuses while users exist
    command.downgrade(config, "0007_purchases_sale_lines")
    engine = create_db_engine(settings.database_url)
    with engine.connect() as conn:
        before = _snapshot(conn)
        assert conn.execute(text("SELECT status FROM pending_actions WHERE id = :i"), {"i": action_id}).scalar_one() == "pending"
    engine.dispose()

    command.upgrade(config, "head")
    engine = create_db_engine(settings.database_url)
    with engine.connect() as conn:
        assert _snapshot(conn) == before
    engine.dispose()

    app = create_app(settings)
    app.state.clock = FakeClock(datetime(2026, 11, 28, 6, 1, tzinfo=UTC))
    with TestClient(app) as client:
        sign_in(client)
        body = client.post(f"/api/assistant/actions/{action_id}/confirm").json()
        assert body["transaction"]["total_paise"] == 50_000 and body["transaction"]["customer"]["id"] == ramesh["id"]
        assert "purchase_result" not in body


def test_downgrade_of_an_empty_0008_restores_0007(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    config = alembic_config(settings.database_url)
    command.upgrade(config, "head")
    command.downgrade(config, "0007_purchases_sale_lines")
    engine = create_db_engine(settings.database_url)
    with engine.connect() as conn:
        assert "pending_purchases" not in set(inspect(conn).get_table_names())
        triggers = {r[0] for r in conn.execute(text("SELECT name FROM sqlite_master WHERE type = 'trigger'"))}
        assert not {t for t in triggers if t.startswith("trg_pending_purchases")}
    engine.dispose()
    command.upgrade(config, "head")


def _conversation(conn, shop_id: int = 1) -> int:  # type: ignore[no-untyped-def]
    conn.execute(
        text("INSERT INTO conversations (shop_id, language, language_locked, state, state_version, created_at, "
             "updated_at) VALUES (:s, 'en', 0, '{}', 0, :now, :now)"),
        {"s": shop_id, "now": NOW},
    )  # fmt: skip
    return int(conn.execute(text("SELECT max(id) FROM conversations")).scalar_one())


def _pending_purchase(conn, conversation_id: int, shop_id: int = 1, key: str = "k1") -> None:  # type: ignore[no-untyped-def]
    conn.execute(
        text("INSERT INTO pending_purchases (shop_id, conversation_id, status, payload, preview, idempotency_key, "
             "expires_at, created_at) VALUES (:s, :c, 'pending', '{}', '{}', :k, :now, :now)"),
        {"s": shop_id, "c": conversation_id, "k": key, "now": NOW},
    )  # fmt: skip


def test_downgrade_is_refused_while_pending_purchases_exist(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    config = alembic_config(settings.database_url)
    command.upgrade(config, "head")
    engine = create_db_engine(settings.database_url)
    with engine.begin() as conn:
        _pending_purchase(conn, _conversation(conn))
    with pytest.raises(RuntimeError, match="Refusing to downgrade 0008"):
        command.downgrade(config, "0007_purchases_sale_lines")
    with engine.connect() as conn:
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "0008_pending_purchases"
    engine.dispose()


def test_database_rules_on_the_new_table(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    command.upgrade(alembic_config(settings.database_url), "head")
    engine = create_db_engine(settings.database_url)
    with engine.begin() as conn:
        conversation = _conversation(conn)
        _pending_purchase(conn, conversation)
    # One pending purchase per conversation.
    with pytest.raises(Exception, match="UNIQUE"), engine.begin() as conn:
        _pending_purchase(conn, conversation, key="k2")
    # Confirmed needs a purchase id, and a purchase id needs confirmed.
    with pytest.raises(Exception, match="confirmed_has_purchase"), engine.begin() as conn:
        conn.execute(text("UPDATE pending_purchases SET status = 'confirmed'"))
    # Another shop's conversation is refused.
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO shops (name, created_at) VALUES ('Other', :now)"), {"now": NOW})
        other = _conversation(conn, shop_id=int(conn.execute(text("SELECT max(id) FROM shops")).scalar_one()))
    with pytest.raises(Exception, match="another shop"), engine.begin() as conn:
        _pending_purchase(conn, other, shop_id=1, key="k3")
    engine.dispose()
