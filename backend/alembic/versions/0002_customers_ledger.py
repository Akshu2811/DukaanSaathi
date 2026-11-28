"""Shops, customers and the append-only ledger.

Revision ID: 0002_customers_ledger
Revises: 0001_baseline
Create Date: 2026-11-28

Timestamps are naive UTC in the database. The app's UTCDateTime type adds the timezone back.
"""
from collections.abc import Sequence
from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import op

revision: str = "0002_customers_ledger"
down_revision: str | None = "0001_baseline"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

DEFAULT_SHOP_ID = 1


def upgrade() -> None:
    shops = op.create_table(
        "shops",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_shops")),
    )
    op.bulk_insert(
        shops,
        [
            {
                "id": DEFAULT_SHOP_ID,
                "name": "My Shop",
                "created_at": datetime.now(UTC).replace(tzinfo=None),
            }
        ],
    )

    op.create_table(
        "customers",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("shop_id", sa.Integer(), nullable=False),
        sa.Column("first_name", sa.String(length=50), nullable=False),
        sa.Column("last_name", sa.String(length=50), nullable=False),
        sa.Column("first_name_key", sa.String(length=100), nullable=False),
        sa.Column("last_name_key", sa.String(length=100), nullable=False),
        sa.Column("mobile", sa.String(length=10), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("1"), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["shop_id"], ["shops.id"], name=op.f("fk_customers_shop_id_shops")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_customers")),
        sa.UniqueConstraint("shop_id", "mobile", name=op.f("uq_customers_shop_id_mobile")),
    )
    op.create_index(
        "ix_customers_shop_name_keys",
        "customers",
        ["shop_id", "first_name_key", "last_name_key"],
    )

    op.create_table(
        "transactions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("shop_id", sa.Integer(), nullable=False),
        sa.Column("customer_id", sa.Integer(), nullable=True),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("total_paise", sa.BigInteger(), nullable=False),
        sa.Column("cash_paise", sa.BigInteger(), nullable=False),
        sa.Column("credit_paise", sa.BigInteger(), nullable=False),
        sa.Column("repayment_paise", sa.BigInteger(), nullable=False),
        sa.Column("balance_delta_paise", sa.BigInteger(), nullable=False),
        sa.Column("note", sa.String(length=200), nullable=True),
        sa.Column("reverses_id", sa.Integer(), nullable=True),
        sa.Column("reason", sa.String(length=200), nullable=True),
        sa.Column("idempotency_key", sa.String(length=64), nullable=True),
        sa.Column("occurred_at", sa.DateTime(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "kind IN ('sale', 'repayment', 'reversal')", name=op.f("ck_transactions_kind")
        ),
        sa.CheckConstraint(
            "kind != 'sale' OR ("
            "total_paise > 0 AND cash_paise >= 0 AND credit_paise >= 0 "
            "AND repayment_paise = 0 AND balance_delta_paise = credit_paise "
            "AND reverses_id IS NULL)",
            name=op.f("ck_transactions_sale_amounts"),
        ),
        sa.CheckConstraint(
            "kind != 'repayment' OR ("
            "repayment_paise > 0 AND customer_id IS NOT NULL "
            "AND total_paise = 0 AND cash_paise = 0 AND credit_paise = 0 "
            "AND balance_delta_paise = -repayment_paise AND reverses_id IS NULL)",
            name=op.f("ck_transactions_repayment_amounts"),
        ),
        sa.CheckConstraint(
            "kind != 'reversal' OR (reverses_id IS NOT NULL AND reason IS NOT NULL)",
            name=op.f("ck_transactions_reversal_reference"),
        ),
        sa.CheckConstraint(
            "cash_paise + credit_paise = total_paise", name=op.f("ck_transactions_sale_split")
        ),
        sa.CheckConstraint(
            "credit_paise = 0 OR customer_id IS NOT NULL",
            name=op.f("ck_transactions_credit_customer"),
        ),
        sa.ForeignKeyConstraint(
            ["customer_id"], ["customers.id"], name=op.f("fk_transactions_customer_id_customers")
        ),
        sa.ForeignKeyConstraint(
            ["reverses_id"],
            ["transactions.id"],
            name=op.f("fk_transactions_reverses_id_transactions"),
        ),
        sa.ForeignKeyConstraint(["shop_id"], ["shops.id"], name=op.f("fk_transactions_shop_id_shops")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_transactions")),
        sa.UniqueConstraint("reverses_id", name=op.f("uq_transactions_reverses_id")),
        sa.UniqueConstraint(
            "shop_id", "idempotency_key", name=op.f("uq_transactions_shop_id_idempotency_key")
        ),
    )
    op.create_index("ix_transactions_shop_customer", "transactions", ["shop_id", "customer_id"])
    op.create_index("ix_transactions_shop_occurred", "transactions", ["shop_id", "occurred_at"])

    # The ledger is append-only. Corrections are reversal rows, never edits or deletes.
    op.execute(
        "CREATE TRIGGER trg_transactions_no_update BEFORE UPDATE ON transactions "
        "BEGIN SELECT RAISE(ABORT, 'transactions are append-only'); END"
    )
    op.execute(
        "CREATE TRIGGER trg_transactions_no_delete BEFORE DELETE ON transactions "
        "BEGIN SELECT RAISE(ABORT, 'transactions are append-only'); END"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_transactions_no_delete")
    op.execute("DROP TRIGGER IF EXISTS trg_transactions_no_update")
    op.drop_index("ix_transactions_shop_occurred", table_name="transactions")
    op.drop_index("ix_transactions_shop_customer", table_name="transactions")
    op.drop_table("transactions")
    op.drop_index("ix_customers_shop_name_keys", table_name="customers")
    op.drop_table("customers")
    op.drop_table("shops")
