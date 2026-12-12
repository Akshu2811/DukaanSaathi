"""Expenses.

Revision ID: 0009_expenses
Revises: 0008_pending_purchases
Create Date: 2026-12-10

Round 3, Module 3. Only adds the `expenses` table, its index and triggers: every existing table
and row is left untouched (a test upgrades a populated 0008 database and compares every row).

Triggers: expenses are append-only (UPDATE and DELETE are refused); a reversal must belong to
the same shop as the expense it reverses (the service checks this too).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009_expenses"
down_revision: str | None = "0008_pending_purchases"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_CATEGORIES = "'rent', 'electricity', 'salary', 'transport', 'maintenance', 'supplies', 'other'"


def upgrade() -> None:
    op.create_table(
        "expenses",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("shop_id", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("category", sa.String(length=16), nullable=False),
        sa.Column("amount_paise", sa.BigInteger(), nullable=False),
        sa.Column("paid_method", sa.String(length=8), nullable=False),
        sa.Column("spent_on", sa.Date(), nullable=False),
        sa.Column("note", sa.String(length=200), nullable=True),
        sa.Column("reverses_id", sa.Integer(), nullable=True),
        sa.Column("reason", sa.String(length=200), nullable=True),
        sa.Column("idempotency_key", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("kind IN ('expense', 'reversal')", name=op.f("ck_expenses_kind")),
        sa.CheckConstraint(f"category IN ({_CATEGORIES})", name=op.f("ck_expenses_category")),
        sa.CheckConstraint("paid_method IN ('cash', 'upi')", name=op.f("ck_expenses_paid_method")),
        sa.CheckConstraint(
            "kind != 'expense' OR (amount_paise > 0 AND reverses_id IS NULL AND reason IS NULL)",
            name=op.f("ck_expenses_expense_amount"),
        ),
        sa.CheckConstraint(
            "kind != 'reversal' OR (amount_paise < 0 AND reverses_id IS NOT NULL AND reason IS NOT NULL)",
            name=op.f("ck_expenses_reversal_amount"),
        ),
        sa.ForeignKeyConstraint(["reverses_id"], ["expenses.id"], name=op.f("fk_expenses_reverses_id_expenses")),
        sa.ForeignKeyConstraint(["shop_id"], ["shops.id"], name=op.f("fk_expenses_shop_id_shops")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_expenses")),
        sa.UniqueConstraint("reverses_id", name=op.f("uq_expenses_reverses_id")),
        sa.UniqueConstraint("shop_id", "idempotency_key", name=op.f("uq_expenses_shop_id_idempotency_key")),
    )
    op.create_index("ix_expenses_shop_date", "expenses", ["shop_id", "spent_on", "id"])
    op.execute(
        "CREATE TRIGGER trg_expenses_no_update BEFORE UPDATE ON expenses "
        "BEGIN SELECT RAISE(ABORT, 'expenses are append-only'); END"
    )
    op.execute(
        "CREATE TRIGGER trg_expenses_no_delete BEFORE DELETE ON expenses "
        "BEGIN SELECT RAISE(ABORT, 'expenses are append-only'); END"
    )
    op.execute(
        "CREATE TRIGGER trg_expenses_same_shop BEFORE INSERT ON expenses "
        "WHEN NEW.reverses_id IS NOT NULL AND (SELECT shop_id FROM expenses WHERE id = NEW.reverses_id) IS NOT NEW.shop_id "
        "BEGIN SELECT RAISE(ABORT, 'the reversal belongs to another shop'); END"
    )


def downgrade() -> None:
    conn = op.get_bind()
    if conn.exec_driver_sql("SELECT 1 FROM expenses LIMIT 1").first() is not None:
        raise RuntimeError(
            "Refusing to downgrade 0009: expenses has rows. Restore a database backup taken "
            "before 0009 instead of dropping recorded expenses."
        )
    for name in ("same_shop", "no_delete", "no_update"):
        op.execute(f"DROP TRIGGER IF EXISTS trg_expenses_{name}")
    op.drop_index("ix_expenses_shop_date", table_name="expenses")
    op.drop_table("expenses")
