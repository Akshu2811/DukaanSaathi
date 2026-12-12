"""Migration 0012 (L6) only adds three triggers to the Round 2 tables `transactions` and
`customer_aliases`: every existing row and schema object stays as it was, `pending_actions` is
untouched, a row that crosses shops is refused by the database itself, same-shop rows (every Round
2 flow) still work, and the downgrade removes exactly those triggers."""

from pathlib import Path

import pytest
from alembic import command
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.core.db import create_db_engine
from tests.conftest import alembic_config, make_settings
from tests.test_migration_0007 import _seed_0006
from tests.test_migration_0009 import _expense
from tests.test_migration_0011 import TABLES_0010

NEW = {"trg_transactions_same_shop_customer", "trg_transactions_same_shop_reversal", "trg_customer_aliases_same_shop"}
NOW = "2026-11-28 06:00:00"


def _schema(conn) -> set:  # type: ignore[no-untyped-def]
    return set(conn.execute(text("SELECT type, name, tbl_name, sql FROM sqlite_master")).all())


def _snapshot(conn) -> dict:  # type: ignore[no-untyped-def]
    return {t: conn.execute(text(f"SELECT * FROM {t} ORDER BY id")).all() for t in (*TABLES_0010, "users", "sessions")}


@pytest.fixture
def upgraded(tmp_path: Path):  # type: ignore[no-untyped-def]
    settings = make_settings(tmp_path)
    config = alembic_config(settings.database_url)
    command.upgrade(config, "0011_users_sessions")
    engine = create_db_engine(settings.database_url)
    with engine.begin() as conn:
        _seed_0006(conn)
        _expense(conn)
        conn.execute(text(f"INSERT INTO shops (id, name, created_at) VALUES (2, 'Second', '{NOW}')"))
        conn.execute(text(
            "INSERT INTO customers (id, shop_id, first_name, last_name, first_name_key, last_name_key, is_active, "
            f"created_at) VALUES (90, 2, 'Sita', 'Devi', 'sita', 'devi', 1, '{NOW}')"
        ))
        before, schema = _snapshot(conn), _schema(conn)
    command.upgrade(config, "0012_round2_same_shop_triggers")
    yield config, engine, before, schema
    engine.dispose()


def test_only_three_triggers_are_added_and_every_row_is_kept(upgraded) -> None:  # type: ignore[no-untyped-def]
    _config, engine, before, schema = upgraded
    with engine.connect() as conn:
        assert _snapshot(conn) == before
        after = _schema(conn)
    assert schema <= after
    added = after - schema
    assert {(kind, name, table) for kind, name, table, _sql in added} == {
        ("trigger", "trg_transactions_same_shop_customer", "transactions"),
        ("trigger", "trg_transactions_same_shop_reversal", "transactions"),
        ("trigger", "trg_customer_aliases_same_shop", "customer_aliases"),
    }
    assert not any(table == "pending_actions" for _k, _n, table, _s in added)


def _sale(conn, shop: int, customer: int | None, key: str) -> int:  # type: ignore[no-untyped-def]
    """A valid sale: on credit for a customer, or all cash for a walk-in."""
    credit, cash = (1000, 0) if customer is not None else (0, 1000)
    conn.execute(text(
        "INSERT INTO transactions (shop_id, customer_id, kind, total_paise, cash_paise, upi_paise, credit_paise, "
        "repayment_paise, balance_delta_paise, idempotency_key, occurred_at, created_at) "
        f"VALUES ({shop}, {customer if customer is not None else 'NULL'}, 'sale', 1000, {cash}, 0, {credit}, 0, "
        f"{credit}, '{key}', '{NOW}', '{NOW}')"
    ))
    return int(conn.execute(text(f"SELECT id FROM transactions WHERE idempotency_key = '{key}'")).scalar_one())


def test_rows_crossing_shops_are_refused_by_the_database(upgraded) -> None:  # type: ignore[no-untyped-def]
    _config, engine, _before, _schema_ = upgraded
    with pytest.raises(IntegrityError, match="customer belongs to another shop"), engine.begin() as conn:
        _sale(conn, 1, 90, "cross")  # shop 1 row, shop 2 customer
    with pytest.raises(IntegrityError, match="alias belongs to another shop"), engine.begin() as conn:
        conn.execute(text(
            "INSERT INTO customer_aliases (shop_id, customer_id, name_part, alias, normalized, script, verified_at, "
            f"created_at) VALUES (1, 90, 'first', 'సీత', 'సీత', 'telugu', '{NOW}', '{NOW}')"
        ))
    with engine.begin() as conn:
        _sale(conn, 2, 90, "same-shop")  # same shop, with a customer: fine
        walk_in = _sale(conn, 2, None, "walk-in")  # a walk-in sale has no customer: not checked
        conn.execute(text(
            "INSERT INTO customer_aliases (shop_id, customer_id, name_part, alias, normalized, script, verified_at, "
            f"created_at) VALUES (2, 90, 'first', 'సీత', 'సీత', 'telugu', '{NOW}', '{NOW}')"
        ))
    reversal = (
        "INSERT INTO transactions (shop_id, customer_id, kind, total_paise, cash_paise, upi_paise, credit_paise, "
        "repayment_paise, balance_delta_paise, reverses_id, reason, idempotency_key, occurred_at, created_at) "
        f"VALUES (:shop, NULL, 'reversal', -1000, -1000, 0, 0, 0, 0, {walk_in}, 'x', :key, '{NOW}', '{NOW}')"
    )
    with pytest.raises(IntegrityError, match="reversed transaction belongs to another shop"), engine.begin() as conn:
        conn.execute(text(reversal), {"shop": 1, "key": "rev-cross"})
    with engine.begin() as conn:
        conn.execute(text(reversal), {"shop": 2, "key": "rev-same"})  # same shop: fine


def test_downgrade_removes_exactly_the_three_triggers(upgraded) -> None:  # type: ignore[no-untyped-def]
    config, engine, before, schema = upgraded
    command.downgrade(config, "0011_users_sessions")
    with engine.connect() as conn:
        assert _schema(conn) == schema
        assert _snapshot(conn) == before
