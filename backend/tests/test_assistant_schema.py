"""Migration 0004 and the database rules that make confirmation safe."""

from datetime import UTC, datetime
from pathlib import Path

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.db import create_db_engine
from app.modules.ledger import service as ledger
from tests.api import register, sale
from tests.conftest import alembic_config, make_settings

NOW = "2026-11-28 06:00:00"


def _conversation(db: Session) -> int:
    db.execute(
        text(
            "INSERT INTO conversations (shop_id, language, language_locked, state, state_version, "
            "created_at, updated_at) VALUES (1, 'en', 0, '{}', 0, :now, :now)"
        ),
        {"now": NOW},
    )
    return int(db.execute(text("SELECT max(id) FROM conversations")).scalar_one())


def _action(db: Session, conversation_id: int, key: str, status: str, tx: int | None = None) -> None:
    db.execute(
        text(
            "INSERT INTO pending_actions (shop_id, conversation_id, kind, status, payload, preview, "
            "evidence, idempotency_key, transaction_id, expires_at, created_at) VALUES "
            "(1, :c, 'sale', :s, '{}', '{}', '{}', :k, :tx, :now, :now)"
        ),
        {"c": conversation_id, "s": status, "k": key, "tx": tx, "now": NOW},
    )


def test_confirmed_requires_a_transaction_and_vice_versa(client: TestClient, db: Session) -> None:
    tx = sale(client, total=1_000, cash=1_000)["transaction"]["id"]
    conv = _conversation(db)
    with pytest.raises(IntegrityError):
        _action(db, conv, "k1", "confirmed", None)
    db.rollback()
    conv = _conversation(db)
    with pytest.raises(IntegrityError):
        _action(db, conv, "k2", "pending", tx)
    db.rollback()
    conv = _conversation(db)
    _action(db, conv, "k3", "confirmed", tx)  # the valid combination
    db.commit()


def test_status_and_transaction_change_together_in_one_statement(
    client: TestClient, db: Session
) -> None:
    tx = sale(client, total=1_000, cash=1_000)["transaction"]["id"]
    conv = _conversation(db)
    _action(db, conv, "k1", "pending")
    with pytest.raises(IntegrityError):  # status alone first would break the rule
        db.execute(text("UPDATE pending_actions SET status = 'confirmed' WHERE idempotency_key = 'k1'"))
    db.rollback()
    conv = _conversation(db)
    _action(db, conv, "k1", "pending")
    updated = db.execute(
        text(
            "UPDATE pending_actions SET status = 'confirmed', transaction_id = :tx "
            "WHERE idempotency_key = 'k1' AND status = 'pending'"
        ),
        {"tx": tx},
    )
    assert updated.rowcount == 1
    db.commit()


def test_one_ledger_row_per_action(client: TestClient, db: Session) -> None:
    tx = sale(client, total=1_000, cash=1_000)["transaction"]["id"]
    conv = _conversation(db)
    _action(db, conv, "k1", "confirmed", tx)
    conv2 = _conversation(db)
    with pytest.raises(IntegrityError):
        _action(db, conv2, "k2", "confirmed", tx)
    db.rollback()


def test_idempotency_key_unique_per_shop(client: TestClient, db: Session) -> None:
    conv = _conversation(db)
    _action(db, conv, "same", "cancelled")
    conv2 = _conversation(db)
    with pytest.raises(IntegrityError):
        _action(db, conv2, "same", "cancelled")
    db.rollback()


def test_only_one_live_action_per_conversation(client: TestClient, db: Session) -> None:
    conv = _conversation(db)
    _action(db, conv, "a", "pending")
    with pytest.raises(IntegrityError):
        _action(db, conv, "b", "pending")
    db.rollback()
    conv = _conversation(db)
    _action(db, conv, "a", "pending")
    db.execute(text("UPDATE pending_actions SET status = 'superseded' WHERE idempotency_key = 'a'"))
    _action(db, conv, "b", "pending")  # allowed once the old one is no longer live
    db.commit()


def test_ledger_commit_false_flushes_without_committing(client: TestClient, db: Session) -> None:
    c = register(client, "Ramesh", "Kumar")
    result = ledger.record_sale(
        db,
        1,
        customer_id=c["id"],
        total_paise=5_000,
        cash_paise=1_000,
        credit_paise=None,
        note=None,
        idempotency_key="flush-only-key",
        now=datetime(2026, 11, 28, 6, tzinfo=UTC),
        commit=False,
    )
    assert result.transaction.id is not None  # flushed: the id exists inside the transaction
    db.rollback()
    count = db.execute(text("SELECT count(*) FROM transactions")).scalar_one()
    db.rollback()
    assert count == 0


def test_upgrade_to_0004_preserves_existing_rows(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    config = alembic_config(settings.database_url)
    command.upgrade(config, "0003_customer_aliases")
    engine = create_db_engine(settings.database_url)
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO customers (id, shop_id, first_name, last_name, first_name_key, "
                "last_name_key, mobile, is_active, created_at) VALUES "
                "(1, 1, 'Ramesh', 'Kumar', 'ramesh', 'kumar', NULL, 1, :now), "
                "(2, 1, 'Suresh', 'Reddy', 'suresh', 'reddy', '9876543210', 1, :now)"
            ),
            {"now": NOW},
        )
        conn.execute(
            text(
                "INSERT INTO customer_aliases (shop_id, customer_id, name_part, alias, normalized, "
                "script, language, verified_at, created_at) VALUES "
                "(1, 2, 'first', 'సురేష్', 'సురేష్', 'telugu', 'te', :now, :now)"
            ),
            {"now": NOW},
        )
        conn.execute(
            text(
                "INSERT INTO transactions (id, shop_id, customer_id, kind, total_paise, cash_paise, "
                "credit_paise, repayment_paise, balance_delta_paise, occurred_at, created_at) VALUES "
                "(1, 1, 1, 'sale', 50000, 20000, 30000, 0, 30000, :now, :now)"
            ),
            {"now": NOW},
        )
        before = {
            table: conn.execute(text(f"SELECT * FROM {table} ORDER BY id")).all()
            for table in ("shops", "customers", "customer_aliases", "transactions")
        }

    command.upgrade(config, "0004_assistant_conversations")  # 0005 has its own test (test_migration_0005.py)
    with engine.connect() as conn:
        for table, rows in before.items():
            assert conn.execute(text(f"SELECT * FROM {table} ORDER BY id")).all() == rows
        assert conn.execute(text("SELECT count(*) FROM pending_actions")).scalar_one() == 0
    command.downgrade(config, "0003_customer_aliases")
    command.upgrade(config, "head")
    engine.dispose()
