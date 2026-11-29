"""UPI as a payment method: upi_paise on sales, repayment_method on repayments.

Revision ID: 0005_upi_payments
Revises: 0004_assistant_conversations
Create Date: 2026-11-29

UPI here is a payment the SHOPKEEPER DECLARES was received by UPI. Nothing is verified with a
bank or a payment app.

SQLite cannot change CHECK constraints in place, so the transactions table is rebuilt with
SQLite's documented procedure (create the new table, copy every row, drop the old table,
rename, recreate indexes and triggers). alembic/env.py turns foreign keys off for the rebuild
(dropping a referenced table needs it). This migration then runs PRAGMA foreign_key_check
itself, inside its own transaction, so any violation rolls the whole rebuild back.

Every existing row is copied unchanged: same id, shop, customer, amounts, note, reversal link,
reason, idempotency key and timestamps. The only new values are:
- upi_paise = 0 for every row (nothing was ever recorded as UPI: the app refused UPI);
- repayment_method = 'cash' for every repayment, and for every reversal of a repayment.
  Until now the app accepted only cash repayments (the forms and the assistant refused UPI)
  and the daily summary counted every repayment as cash collected, so 'cash' is what those
  rows already meant. Other rows get NULL (not applicable).

Downgrade is only allowed while no UPI amount or UPI repayment exists: removing the columns
would otherwise turn UPI money into something else. It refuses instead of losing data.
"""
from collections.abc import Sequence

from alembic import op

revision: str = "0005_upi_payments"
down_revision: str | None = "0004_assistant_conversations"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_COMMON_COLUMNS = (
    "id, shop_id, customer_id, kind, total_paise, cash_paise, credit_paise, repayment_paise, "
    "balance_delta_paise, note, reverses_id, reason, idempotency_key, occurred_at, created_at"
)

_FOREIGN_KEYS_AND_UNIQUES = """
    CONSTRAINT fk_transactions_customer_id_customers FOREIGN KEY(customer_id) REFERENCES customers (id),
    CONSTRAINT fk_transactions_reverses_id_transactions FOREIGN KEY(reverses_id) REFERENCES transactions (id),
    CONSTRAINT fk_transactions_shop_id_shops FOREIGN KEY(shop_id) REFERENCES shops (id),
    CONSTRAINT uq_transactions_reverses_id UNIQUE (reverses_id),
    CONSTRAINT uq_transactions_shop_id_idempotency_key UNIQUE (shop_id, idempotency_key)
"""

_NEW_TABLE = f"""
CREATE TABLE transactions_new (
    id INTEGER NOT NULL,
    shop_id INTEGER NOT NULL,
    customer_id INTEGER,
    kind VARCHAR(16) NOT NULL,
    total_paise BIGINT NOT NULL,
    cash_paise BIGINT NOT NULL,
    upi_paise BIGINT DEFAULT 0 NOT NULL,
    credit_paise BIGINT NOT NULL,
    repayment_paise BIGINT NOT NULL,
    repayment_method VARCHAR(8),
    balance_delta_paise BIGINT NOT NULL,
    note VARCHAR(200),
    reverses_id INTEGER,
    reason VARCHAR(200),
    idempotency_key VARCHAR(64),
    occurred_at DATETIME NOT NULL,
    created_at DATETIME NOT NULL,
    CONSTRAINT pk_transactions PRIMARY KEY (id),
    CONSTRAINT ck_transactions_kind CHECK (kind IN ('sale', 'repayment', 'reversal')),
    CONSTRAINT ck_transactions_sale_amounts CHECK (kind != 'sale' OR (total_paise > 0 AND cash_paise >= 0 AND upi_paise >= 0 AND credit_paise >= 0 AND repayment_paise = 0 AND balance_delta_paise = credit_paise AND reverses_id IS NULL AND repayment_method IS NULL)),
    CONSTRAINT ck_transactions_repayment_amounts CHECK (kind != 'repayment' OR (repayment_paise > 0 AND customer_id IS NOT NULL AND total_paise = 0 AND cash_paise = 0 AND upi_paise = 0 AND credit_paise = 0 AND balance_delta_paise = -repayment_paise AND reverses_id IS NULL AND repayment_method IS NOT NULL)),
    CONSTRAINT ck_transactions_reversal_reference CHECK (kind != 'reversal' OR (reverses_id IS NOT NULL AND reason IS NOT NULL)),
    CONSTRAINT ck_transactions_reversal_method CHECK (kind != 'reversal' OR ((repayment_paise = 0) = (repayment_method IS NULL))),
    CONSTRAINT ck_transactions_repayment_method CHECK (repayment_method IS NULL OR repayment_method IN ('cash', 'upi')),
    CONSTRAINT ck_transactions_sale_split CHECK (cash_paise + upi_paise + credit_paise = total_paise),
    CONSTRAINT ck_transactions_credit_customer CHECK (credit_paise = 0 OR customer_id IS NOT NULL),
{_FOREIGN_KEYS_AND_UNIQUES})
"""

_OLD_TABLE = f"""
CREATE TABLE transactions_new (
    id INTEGER NOT NULL,
    shop_id INTEGER NOT NULL,
    customer_id INTEGER,
    kind VARCHAR(16) NOT NULL,
    total_paise BIGINT NOT NULL,
    cash_paise BIGINT NOT NULL,
    credit_paise BIGINT NOT NULL,
    repayment_paise BIGINT NOT NULL,
    balance_delta_paise BIGINT NOT NULL,
    note VARCHAR(200),
    reverses_id INTEGER,
    reason VARCHAR(200),
    idempotency_key VARCHAR(64),
    occurred_at DATETIME NOT NULL,
    created_at DATETIME NOT NULL,
    CONSTRAINT pk_transactions PRIMARY KEY (id),
    CONSTRAINT ck_transactions_kind CHECK (kind IN ('sale', 'repayment', 'reversal')),
    CONSTRAINT ck_transactions_sale_amounts CHECK (kind != 'sale' OR (total_paise > 0 AND cash_paise >= 0 AND credit_paise >= 0 AND repayment_paise = 0 AND balance_delta_paise = credit_paise AND reverses_id IS NULL)),
    CONSTRAINT ck_transactions_repayment_amounts CHECK (kind != 'repayment' OR (repayment_paise > 0 AND customer_id IS NOT NULL AND total_paise = 0 AND cash_paise = 0 AND credit_paise = 0 AND balance_delta_paise = -repayment_paise AND reverses_id IS NULL)),
    CONSTRAINT ck_transactions_reversal_reference CHECK (kind != 'reversal' OR (reverses_id IS NOT NULL AND reason IS NOT NULL)),
    CONSTRAINT ck_transactions_sale_split CHECK (cash_paise + credit_paise = total_paise),
    CONSTRAINT ck_transactions_credit_customer CHECK (credit_paise = 0 OR customer_id IS NOT NULL),
{_FOREIGN_KEYS_AND_UNIQUES})
"""


def _swap_in_new_table() -> None:
    """Replace transactions with transactions_new (already filled), keeping indexes and triggers."""
    op.execute("DROP TRIGGER trg_transactions_no_update")
    op.execute("DROP TRIGGER trg_transactions_no_delete")
    op.execute("DROP INDEX ix_transactions_shop_customer")
    op.execute("DROP INDEX ix_transactions_shop_occurred")
    op.execute("DROP TABLE transactions")
    op.execute("ALTER TABLE transactions_new RENAME TO transactions")
    op.execute("CREATE INDEX ix_transactions_shop_customer ON transactions (shop_id, customer_id)")
    op.execute("CREATE INDEX ix_transactions_shop_occurred ON transactions (shop_id, occurred_at)")
    # The ledger stays append-only. Corrections are reversal rows, never edits or deletes.
    op.execute(
        "CREATE TRIGGER trg_transactions_no_update BEFORE UPDATE ON transactions "
        "BEGIN SELECT RAISE(ABORT, 'transactions are append-only'); END"
    )
    op.execute(
        "CREATE TRIGGER trg_transactions_no_delete BEFORE DELETE ON transactions "
        "BEGIN SELECT RAISE(ABORT, 'transactions are append-only'); END"
    )


def _check_foreign_keys() -> None:
    """Run inside this migration's transaction (Alembic commits each migration separately on
    SQLite), so a violation rolls the whole rebuild back: the version stays where it was and
    the original transactions table, rows, indexes and triggers are kept."""
    violations = op.get_bind().exec_driver_sql("PRAGMA foreign_key_check").all()
    if violations:
        raise RuntimeError(
            f"Foreign key check failed; the migration was rolled back and nothing changed: {violations}"
        )


def _check_row_count() -> None:
    bind = op.get_bind()
    old = bind.exec_driver_sql("SELECT count(*) FROM transactions").scalar_one()
    new = bind.exec_driver_sql("SELECT count(*) FROM transactions_new").scalar_one()
    if old != new:
        raise RuntimeError(f"Copied {new} of {old} transactions; aborting the migration.")


def upgrade() -> None:
    op.execute(_NEW_TABLE)
    op.execute(
        f"INSERT INTO transactions_new ({_COMMON_COLUMNS}, upi_paise, repayment_method) "
        f"SELECT {_COMMON_COLUMNS}, 0, "
        "CASE WHEN kind = 'repayment' THEN 'cash' "
        "WHEN kind = 'reversal' AND repayment_paise != 0 THEN 'cash' "
        "ELSE NULL END "
        "FROM transactions ORDER BY id"
    )
    _check_row_count()
    _swap_in_new_table()
    _check_foreign_keys()


def downgrade() -> None:
    bind = op.get_bind()
    upi_rows = bind.exec_driver_sql(
        "SELECT count(*) FROM transactions WHERE upi_paise != 0 OR repayment_method = 'upi'"
    ).scalar_one()
    if upi_rows:
        raise RuntimeError(
            f"{upi_rows} transactions record UPI payments. Downgrading would lose that information, "
            "so it is refused. Restore a backup taken before 0005 instead."
        )
    op.execute(_OLD_TABLE)
    op.execute(
        f"INSERT INTO transactions_new ({_COMMON_COLUMNS}) "
        f"SELECT {_COMMON_COLUMNS} FROM transactions ORDER BY id"
    )
    _check_row_count()
    _swap_in_new_table()
    _check_foreign_keys()
