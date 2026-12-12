"""Upgrading an existing database keeps every customer, id and ledger row."""

from pathlib import Path

from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import inspect, text

from app.core.db import create_db_engine
from app.main import create_app
from tests.api import sign_in
from tests.conftest import alembic_config, make_settings

PHASE1_COLUMNS = (
    "id, shop_id, customer_id, kind, total_paise, cash_paise, credit_paise, repayment_paise, "
    "balance_delta_paise, note, reverses_id, reason, idempotency_key, occurred_at, created_at"
)


def test_upgrade_from_phase_one_preserves_customers_and_ledger(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    config = alembic_config(settings.database_url)
    command.upgrade(config, "0002_customers_ledger")

    engine = create_db_engine(settings.database_url)
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO customers (id, shop_id, first_name, last_name, first_name_key, "
                "last_name_key, mobile, is_active, created_at) VALUES "
                "(1, 1, 'Ramesh', 'Kumar', 'ramesh', 'kumar', NULL, 1, '2026-11-28 06:00:00'), "
                "(2, 1, 'రమేష్', 'రెడ్డి', 'రమేష్', 'రెడ్డి', '9876543210', 1, '2026-11-28 06:00:00')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO transactions (id, shop_id, customer_id, kind, total_paise, cash_paise, "
                "credit_paise, repayment_paise, balance_delta_paise, reverses_id, reason, "
                "occurred_at, created_at) VALUES "
                "(1, 1, 1, 'sale', 50000, 20000, 30000, 0, 30000, NULL, NULL, '2026-11-28 06:00:00', '2026-11-28 06:00:00'), "
                "(2, 1, 1, 'repayment', 0, 0, 0, 10000, -10000, NULL, NULL, '2026-11-28 06:01:00', '2026-11-28 06:01:00'), "
                "(3, 1, 1, 'reversal', 0, 0, 0, -10000, 10000, 2, 'test', '2026-11-28 06:02:00', '2026-11-28 06:02:00'), "
                "(4, 1, 2, 'sale', 7000, 0, 7000, 0, 7000, NULL, NULL, '2026-11-28 06:03:00', '2026-11-28 06:03:00')"
            )
        )
        before_customers = conn.execute(text("SELECT * FROM customers ORDER BY id")).all()
        # Every Phase 1 column, by name: 0005 adds columns, so SELECT * would differ.
        before_tx = conn.execute(text(f"SELECT {PHASE1_COLUMNS} FROM transactions ORDER BY id")).all()

    command.upgrade(config, "head")

    with engine.connect() as conn:
        assert conn.execute(text("SELECT * FROM customers ORDER BY id")).all() == before_customers
        assert conn.execute(text(f"SELECT {PHASE1_COLUMNS} FROM transactions ORDER BY id")).all() == before_tx
        # 0005: nothing was UPI; repayments (and their reversals) were cash.
        assert conn.execute(text("SELECT id, upi_paise, repayment_method FROM transactions ORDER BY id")).all() == [
            (1, 0, None),
            (2, 0, "cash"),
            (3, 0, "cash"),
            (4, 0, None),
        ]
    assert "customer_aliases" in inspect(engine).get_table_names()
    engine.dispose()

    with TestClient(create_app(settings)) as client:

        sign_in(client)
        assert client.get("/api/health").json()["status"] == "ok"
        assert client.get("/api/customers/1").json()["balance_paise"] == 30_000
        legacy = client.get("/api/customers/2").json()
        assert legacy["name_needs_review"] is True
        assert legacy["balance_paise"] == 7_000
        assert client.get("/api/ledger/transactions/2").json()["reversed_by_id"] == 3
