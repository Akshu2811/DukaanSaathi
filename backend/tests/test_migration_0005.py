"""Migration 0005 (UPI) rebuilds the transactions table. Every existing row, id, reference,
key and timestamp must survive, and the append-only guarantees must still hold."""

import sqlite3
from pathlib import Path

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.exc import IntegrityError

from app.core.db import create_db_engine
from app.main import create_app
from tests.api import sign_in
from tests.conftest import alembic_config, make_settings

NOW = "2026-11-28 06:00:00"
OLD_COLUMNS = (
    "id, shop_id, customer_id, kind, total_paise, cash_paise, credit_paise, repayment_paise, "
    "balance_delta_paise, note, reverses_id, reason, idempotency_key, occurred_at, created_at"
)


def _seed_0004(engine: Engine) -> None:
    """A realistic 0004 database: sales, repayments, reversals of both, and a confirmed
    assistant action that references a ledger row."""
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
                f"INSERT INTO transactions ({OLD_COLUMNS}) VALUES "
                "(1, 1, 1, 'sale', 50000, 20000, 30000, 0, 30000, 'rice', NULL, NULL, 'key-sale-1', '2026-11-28 06:00:00', '2026-11-28 06:00:01'), "
                "(2, 1, 1, 'repayment', 0, 0, 0, 10000, -10000, NULL, NULL, NULL, 'key-repay-2', '2026-11-28 06:01:00', '2026-11-28 06:01:01'), "
                "(3, 1, 1, 'reversal', 0, 0, 0, -10000, 10000, NULL, 2, 'wrong amount', 'key-rev-3', '2026-11-28 06:02:00', '2026-11-28 06:02:01'), "
                "(4, 1, NULL, 'sale', 12000, 12000, 0, 0, 0, NULL, NULL, NULL, 'key-walkin-4', '2026-11-28 06:03:00', '2026-11-28 06:03:01'), "
                "(5, 1, NULL, 'reversal', -12000, -12000, 0, 0, 0, NULL, 4, 'test', 'key-rev-5', '2026-11-28 06:04:00', '2026-11-28 06:04:01'), "
                "(6, 1, 2, 'sale', 7000, 0, 7000, 0, 7000, NULL, NULL, NULL, 'key-sale-6', '2026-11-28 06:05:00', '2026-11-28 06:05:01'), "
                "(7, 1, 2, 'repayment', 0, 0, 0, 2000, -2000, 'part', NULL, NULL, 'key-repay-7', '2026-11-28 06:06:00', '2026-11-28 06:06:01')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO conversations (id, shop_id, language, language_locked, state, state_version, "
                "created_at, updated_at) VALUES (1, 1, 'en', 0, '{}', 0, :now, :now)"
            ),
            {"now": NOW},
        )
        conn.execute(
            text(
                "INSERT INTO pending_actions (shop_id, conversation_id, kind, status, payload, preview, "
                "evidence, idempotency_key, transaction_id, expires_at, created_at, resolved_at) VALUES "
                "(1, 1, 'sale', 'confirmed', '{}', '{}', '{}', 'key-sale-6', 6, :now, :now, :now)"
            ),
            {"now": NOW},
        )


def _rows(engine: Engine, sql: str) -> list[tuple]:
    with engine.connect() as conn:
        return [tuple(r) for r in conn.execute(text(sql))]


def _schema(engine: Engine) -> dict[str, str | None]:
    return dict(_rows(engine, "SELECT name, sql FROM sqlite_master WHERE tbl_name = 'transactions' AND name NOT LIKE 'sqlite_%'"))


@pytest.fixture
def migrated(tmp_path: Path):  # type: ignore[no-untyped-def]
    settings = make_settings(tmp_path)
    config = alembic_config(settings.database_url)
    command.upgrade(config, "0004_assistant_conversations")
    engine = create_db_engine(settings.database_url)
    _seed_0004(engine)
    before = {
        "transactions": _rows(engine, f"SELECT {OLD_COLUMNS} FROM transactions ORDER BY id"),
        "pending_actions": _rows(engine, "SELECT * FROM pending_actions ORDER BY id"),
        "customers": _rows(engine, "SELECT * FROM customers ORDER BY id"),
    }
    command.upgrade(config, "0005_upi_payments")
    yield settings, config, engine, before
    engine.dispose()


def test_every_row_and_reference_is_preserved(migrated) -> None:  # type: ignore[no-untyped-def]
    _settings, _config, engine, before = migrated
    assert _rows(engine, f"SELECT {OLD_COLUMNS} FROM transactions ORDER BY id") == before["transactions"]
    assert _rows(engine, "SELECT * FROM pending_actions ORDER BY id") == before["pending_actions"]
    assert _rows(engine, "SELECT * FROM customers ORDER BY id") == before["customers"]
    assert _rows(engine, "SELECT version_num FROM alembic_version") == [("0005_upi_payments",)]


def test_backfill_upi_zero_and_repayments_cash(migrated) -> None:  # type: ignore[no-untyped-def]
    _settings, _config, engine, _before = migrated
    assert _rows(engine, "SELECT id, upi_paise, repayment_method FROM transactions ORDER BY id") == [
        (1, 0, None),  # sale
        (2, 0, "cash"),  # repayment: the app only ever accepted cash
        (3, 0, "cash"),  # its reversal keeps the method
        (4, 0, None),
        (5, 0, None),  # reversal of a sale
        (6, 0, None),
        (7, 0, "cash"),
    ]


def test_indexes_triggers_and_foreign_keys(migrated) -> None:  # type: ignore[no-untyped-def]
    _settings, _config, engine, _before = migrated
    schema = _schema(engine)
    assert {"transactions", "ix_transactions_shop_customer", "ix_transactions_shop_occurred",
            "trg_transactions_no_update", "trg_transactions_no_delete"} <= set(schema)
    assert "transactions_new" not in {r[0] for r in _rows(engine, "SELECT name FROM sqlite_master")}
    table = schema["transactions"] or ""
    assert "cash_paise + upi_paise + credit_paise = total_paise" in table
    assert "REFERENCES transactions (id)" in table and "uq_transactions_shop_id_idempotency_key" in table
    assert _rows(engine, "PRAGMA foreign_key_check") == []
    assert _rows(engine, "PRAGMA integrity_check") == [("ok",)]
    # The pending action still points at the same ledger row.
    assert _rows(engine, "SELECT transaction_id FROM pending_actions") == [(6,)]


def test_ledger_is_still_append_only(migrated) -> None:  # type: ignore[no-untyped-def]
    _settings, _config, engine, _before = migrated
    for sql in ("UPDATE transactions SET note = 'x' WHERE id = 1", "DELETE FROM transactions WHERE id = 1"):
        with pytest.raises(IntegrityError, match="append-only"), engine.begin() as conn:
            conn.execute(text(sql))


def test_new_constraints_hold(migrated) -> None:  # type: ignore[no-untyped-def]
    _settings, _config, engine, _before = migrated
    bad = [
        # cash + upi + credit must equal total
        "(20, 1, 1, 'sale', 1000, 500, 400, 0, 0, NULL, 0, NULL, NULL, NULL, 'k20')",
        # a repayment needs a method
        "(21, 1, 1, 'repayment', 0, 0, 0, 0, 100, NULL, -100, NULL, NULL, NULL, 'k21')",
        # an unknown method
        "(22, 1, 1, 'repayment', 0, 0, 0, 0, 100, 'card', -100, NULL, NULL, NULL, 'k22')",
        # a sale has no repayment method
        "(23, 1, 1, 'sale', 1000, 1000, 0, 0, 0, 'cash', 0, NULL, NULL, NULL, 'k23')",
        # negative UPI on a sale
        "(24, 1, 1, 'sale', 1000, 1100, -100, 0, 0, NULL, 0, NULL, NULL, NULL, 'k24')",
    ]
    columns = (
        "id, shop_id, customer_id, kind, total_paise, cash_paise, upi_paise, credit_paise, "
        "repayment_paise, repayment_method, balance_delta_paise, note, reverses_id, reason, idempotency_key"
    )
    for values in bad:
        with pytest.raises(IntegrityError), engine.begin() as conn:
            conn.execute(text(f"INSERT INTO transactions ({columns}, occurred_at, created_at) VALUES "
                              f"{values[:-1]}, '{NOW}', '{NOW}')"))


def test_app_reads_old_rows_correctly(migrated) -> None:  # type: ignore[no-untyped-def]
    settings, config, _engine, _before = migrated
    command.upgrade(config, "head")  # the app needs every later migration too (0006 adds tables only)
    with TestClient(create_app(settings)) as client:
        sign_in(client)
        assert client.get("/api/health").json()["status"] == "ok"
        assert client.get("/api/customers/1").json()["balance_paise"] == 30_000
        assert client.get("/api/customers/2").json()["balance_paise"] == 5_000
        assert client.get("/api/ledger/transactions/2").json()["repayment_method"] == "cash"
        assert client.get("/api/ledger/transactions/2").json()["reversed_by_id"] == 3
        report = client.get("/api/reports/daily", params={"date": "2026-11-28"}).json()
        # Before 0005: cash collected = net cash sales (20000) + net repayments (2000) = 22000.
        assert report["cash_collected_paise"] == 22_000
        assert report["upi_collected_paise"] == 0
        assert report["total_collected_paise"] == 22_000
        # A replayed old idempotency key still returns the original row, not a new one.
        replay = client.post(
            "/api/ledger/repayments",
            json={"customer_id": 2, "amount_paise": 2000, "method": "cash", "note": "part", "confirmed": True,
                  "idempotency_key": "key-repay-7"},
        )
        assert replay.status_code == 200 and replay.json()["transaction"]["id"] == 7


def test_downgrade_without_upi_restores_the_old_table(migrated) -> None:  # type: ignore[no-untyped-def]
    _settings, config, engine, before = migrated
    command.downgrade(config, "0004_assistant_conversations")
    assert _rows(engine, "SELECT * FROM transactions ORDER BY id") == before["transactions"]
    assert _rows(engine, "PRAGMA foreign_key_check") == []
    assert {"trg_transactions_no_update", "trg_transactions_no_delete"} <= set(_schema(engine))
    command.upgrade(config, "0005_upi_payments")
    assert _rows(engine, f"SELECT {OLD_COLUMNS} FROM transactions ORDER BY id") == before["transactions"]


def test_downgrade_is_refused_when_upi_exists(migrated) -> None:  # type: ignore[no-untyped-def]
    _settings, config, engine, _before = migrated
    # A UPI sale saved at 0005. (Inserted directly: since Round 3 Module 4 the API needs the
    # users table and later tables, which this 0005 database does not have yet.)
    with engine.begin() as conn:
        conn.execute(text(
            "INSERT INTO transactions (shop_id, customer_id, kind, total_paise, cash_paise, upi_paise, "
            "credit_paise, repayment_paise, balance_delta_paise, idempotency_key, occurred_at, created_at) "
            f"VALUES (1, NULL, 'sale', 5000, 0, 5000, 0, 0, 0, 'key-upi-sale', '{NOW}', '{NOW}')"
        ))
    snapshot = _rows(engine, "SELECT * FROM transactions ORDER BY id")
    with pytest.raises(RuntimeError, match="UPI"):
        command.downgrade(config, "0004_assistant_conversations")
    # Nothing changed: the refused downgrade rolled back completely.
    assert _rows(engine, "SELECT * FROM transactions ORDER BY id") == snapshot
    assert _rows(engine, "SELECT version_num FROM alembic_version") == [("0005_upi_payments",)]


# --- A foreign-key violation rolls the migration back (review fix) -----------------------


def _orphan(path: str, sql: str) -> None:
    """Insert a row whose customer does not exist. Python's sqlite3 has foreign keys off by
    default, which is how such a row could have got into an old database."""
    conn = sqlite3.connect(path)
    conn.execute(sql)
    conn.commit()
    conn.close()


def _snapshot(path: str) -> dict[str, object]:
    conn = sqlite3.connect(path)
    try:
        return {
            "version": conn.execute("SELECT version_num FROM alembic_version").fetchall(),
            "tables": sorted(r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")),
            "schema": sorted(
                conn.execute("SELECT type, name, sql FROM sqlite_master WHERE tbl_name = 'transactions'").fetchall(),
                key=lambda r: (r[0], r[1]),
            ),
            "rows": conn.execute("SELECT * FROM transactions ORDER BY id").fetchall(),
        }
    finally:
        conn.close()


def test_upgrade_with_an_orphaned_reference_rolls_back_completely(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    config = alembic_config(settings.database_url)
    command.upgrade(config, "0004_assistant_conversations")
    engine = create_db_engine(settings.database_url)
    _seed_0004(engine)
    engine.dispose()
    path = settings.database_url.removeprefix("sqlite:///")
    _orphan(
        path,
        f"INSERT INTO transactions ({OLD_COLUMNS}) VALUES (8, 1, 999, 'sale', 100, 100, 0, 0, 0, NULL, NULL, NULL, "
        "'key-orphan', '2026-11-28 07:00:00', '2026-11-28 07:00:00')",
    )
    before = _snapshot(path)
    assert before["version"] == [("0004_assistant_conversations",)]

    with pytest.raises(RuntimeError, match="rolled back"):
        command.upgrade(config, "0005_upi_payments")

    after = _snapshot(path)
    assert after == before  # version, tables, columns, indexes, triggers and every row
    assert "transactions_new" not in after["tables"]  # type: ignore[operator]
    assert after["version"] == [("0004_assistant_conversations",)]
    assert {r[1] for r in after["schema"]} >= {  # type: ignore[union-attr]
        "ix_transactions_shop_customer", "ix_transactions_shop_occurred",
        "trg_transactions_no_update", "trg_transactions_no_delete",
    }


def test_downgrade_with_an_orphaned_reference_rolls_back_completely(migrated) -> None:  # type: ignore[no-untyped-def]
    settings, config, _engine, _before = migrated
    path = settings.database_url.removeprefix("sqlite:///")
    _orphan(
        path,
        "INSERT INTO transactions (id, shop_id, customer_id, kind, total_paise, cash_paise, upi_paise, credit_paise, "
        "repayment_paise, repayment_method, balance_delta_paise, idempotency_key, occurred_at, created_at) VALUES "
        "(8, 1, 999, 'sale', 100, 100, 0, 0, 0, NULL, 0, 'key-orphan', '2026-11-28 07:00:00', '2026-11-28 07:00:00')",
    )
    before = _snapshot(path)

    with pytest.raises(RuntimeError, match="rolled back"):
        command.downgrade(config, "0004_assistant_conversations")

    after = _snapshot(path)
    assert after == before
    assert after["version"] == [("0005_upi_payments",)]
    assert "transactions_new" not in after["tables"]  # type: ignore[operator]
