"""Purchases, purchase lines and product lines on sales.

Revision ID: 0007_purchases_sale_lines
Revises: 0006_products_inventory_audit
Create Date: 2026-12-10

Round 3, Module 2. Only adds tables, indexes and triggers: every existing table and row,
including `transactions` and `stock_movements`, is left untouched (a test upgrades a populated
0006 database and compares every row).

Triggers:
- purchases, purchase_lines and sale_lines are append-only (UPDATE and DELETE are refused).
- A purchase line must belong to the same shop as its purchase and its product; a sale line
  to the same shop as its transaction and its product. The services already check this; the
  triggers are a second line of defence.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007_purchases_sale_lines"
down_revision: str | None = "0006_products_inventory_audit"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_APPEND_ONLY = ("purchases", "purchase_lines", "sale_lines")
# table -> (parent table, parent column) pairs whose shop_id must equal the row's shop_id
_SAME_SHOP = {
    "purchase_lines": (("purchases", "purchase_id"), ("products", "product_id")),
    "sale_lines": (("transactions", "transaction_id"), ("products", "product_id")),
}


def upgrade() -> None:
    op.create_table(
        "purchases",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("shop_id", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("supplier_name", sa.String(length=80), nullable=True),
        sa.Column("purchased_on", sa.Date(), nullable=False),
        sa.Column("total_paise", sa.BigInteger(), nullable=False),
        sa.Column("paid_paise", sa.BigInteger(), nullable=False),
        sa.Column("paid_method", sa.String(length=8), nullable=True),
        sa.Column("payment_status", sa.String(length=8), nullable=False),
        sa.Column("note", sa.String(length=200), nullable=True),
        sa.Column("reverses_id", sa.Integer(), nullable=True),
        sa.Column("reason", sa.String(length=200), nullable=True),
        sa.Column("idempotency_key", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "(paid_paise = 0) = (paid_method IS NULL) AND (paid_method IS NULL OR paid_method IN ('cash', 'upi'))",
            name=op.f("ck_purchases_paid_method"),
        ),
        sa.CheckConstraint(
            "kind != 'purchase' OR (total_paise > 0 AND paid_paise >= 0 AND paid_paise <= total_paise "
            "AND reverses_id IS NULL AND reason IS NULL)",
            name=op.f("ck_purchases_purchase_amounts"),
        ),
        sa.CheckConstraint(
            "kind != 'reversal' OR (total_paise < 0 AND paid_paise <= 0 AND paid_paise >= total_paise "
            "AND reverses_id IS NOT NULL AND reason IS NOT NULL)",
            name=op.f("ck_purchases_reversal_amounts"),
        ),
        sa.CheckConstraint("kind IN ('purchase', 'reversal')", name=op.f("ck_purchases_kind")),
        sa.CheckConstraint(
            "payment_status = CASE WHEN paid_paise = 0 THEN 'unpaid' "
            "WHEN paid_paise = total_paise THEN 'paid' ELSE 'partial' END",
            name=op.f("ck_purchases_payment_status"),
        ),
        sa.ForeignKeyConstraint(["reverses_id"], ["purchases.id"], name=op.f("fk_purchases_reverses_id_purchases")),
        sa.ForeignKeyConstraint(["shop_id"], ["shops.id"], name=op.f("fk_purchases_shop_id_shops")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_purchases")),
        sa.UniqueConstraint("reverses_id", name=op.f("uq_purchases_reverses_id")),
        sa.UniqueConstraint("shop_id", "idempotency_key", name=op.f("uq_purchases_shop_id_idempotency_key")),
    )
    op.create_index("ix_purchases_shop_date", "purchases", ["shop_id", "purchased_on", "id"])

    for table, parent, parent_fk in (("purchase_lines", "purchases", "purchase_id"), ("sale_lines", "transactions", "transaction_id")):
        op.create_table(
            table,
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("shop_id", sa.Integer(), nullable=False),
            sa.Column(parent_fk, sa.Integer(), nullable=False),
            sa.Column("product_id", sa.Integer(), nullable=False),
            sa.Column("quantity_milli", sa.BigInteger(), nullable=False),
            sa.Column("line_total_paise", sa.BigInteger(), nullable=False),
            sa.Column("movement_id", sa.Integer(), nullable=True),
            sa.CheckConstraint("line_total_paise > 0", name=op.f(f"ck_{table}_line_total")),
            sa.CheckConstraint("quantity_milli > 0", name=op.f(f"ck_{table}_quantity")),
            sa.ForeignKeyConstraint(
                ["movement_id"], ["stock_movements.id"], name=op.f(f"fk_{table}_movement_id_stock_movements")
            ),
            sa.ForeignKeyConstraint(["product_id"], ["products.id"], name=op.f(f"fk_{table}_product_id_products")),
            sa.ForeignKeyConstraint([parent_fk], [f"{parent}.id"], name=op.f(f"fk_{table}_{parent_fk}_{parent}")),
            sa.ForeignKeyConstraint(["shop_id"], ["shops.id"], name=op.f(f"fk_{table}_shop_id_shops")),
            sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{table}")),
            sa.UniqueConstraint("movement_id", name=op.f(f"uq_{table}_movement_id")),
        )
    op.create_index("ix_purchase_lines_purchase", "purchase_lines", ["purchase_id"])
    op.create_index("ix_purchase_lines_shop_product", "purchase_lines", ["shop_id", "product_id"])
    op.create_index("ix_sale_lines_transaction", "sale_lines", ["transaction_id"])
    op.create_index("ix_sale_lines_shop_product", "sale_lines", ["shop_id", "product_id"])

    for table in _APPEND_ONLY:
        op.execute(
            f"CREATE TRIGGER trg_{table}_no_update BEFORE UPDATE ON {table} "
            f"BEGIN SELECT RAISE(ABORT, '{table} are append-only'); END"
        )
        op.execute(
            f"CREATE TRIGGER trg_{table}_no_delete BEFORE DELETE ON {table} "
            f"BEGIN SELECT RAISE(ABORT, '{table} are append-only'); END"
        )
    for table, parents in _SAME_SHOP.items():
        checks = " OR ".join(
            f"(SELECT shop_id FROM {parent} WHERE id = NEW.{column}) IS NOT NEW.shop_id" for parent, column in parents
        )
        op.execute(
            f"CREATE TRIGGER trg_{table}_same_shop BEFORE INSERT ON {table} "
            f"WHEN {checks} "
            "BEGIN SELECT RAISE(ABORT, 'the line belongs to another shop'); END"
        )


def downgrade() -> None:
    conn = op.get_bind()
    for table in _APPEND_ONLY:
        if conn.exec_driver_sql(f"SELECT 1 FROM {table} LIMIT 1").first() is not None:
            raise RuntimeError(
                f"Refusing to downgrade 0007: {table} has rows. Restore a database backup taken "
                "before 0007 instead of dropping recorded purchases and sales."
            )
    for table in _SAME_SHOP:
        op.execute(f"DROP TRIGGER IF EXISTS trg_{table}_same_shop")
    for table in _APPEND_ONLY:
        op.execute(f"DROP TRIGGER IF EXISTS trg_{table}_no_delete")
        op.execute(f"DROP TRIGGER IF EXISTS trg_{table}_no_update")
    op.drop_index("ix_sale_lines_shop_product", table_name="sale_lines")
    op.drop_index("ix_sale_lines_transaction", table_name="sale_lines")
    op.drop_index("ix_purchase_lines_shop_product", table_name="purchase_lines")
    op.drop_index("ix_purchase_lines_purchase", table_name="purchase_lines")
    op.drop_table("sale_lines")
    op.drop_table("purchase_lines")
    op.drop_index("ix_purchases_shop_date", table_name="purchases")
    op.drop_table("purchases")
