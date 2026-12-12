"""Products, product aliases, append-only stock movements and the append-only audit log.

Revision ID: 0006_products_inventory_audit
Revises: 0005_upi_payments
Create Date: 2026-12-10

Round 3, Module 1. Only adds tables, indexes and triggers: every existing table and row is
left untouched (a test upgrades a populated 0005 database and compares every row).

Triggers:
- stock_movements and audit_events are append-only (UPDATE and DELETE are refused), like
  transactions since 0002.
- A product alias or a stock movement must belong to the same shop as its product. The
  services already check this; the triggers are a second line of defence against a code path
  that forgets.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006_products_inventory_audit"
down_revision: str | None = "0005_upi_payments"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_APPEND_ONLY = ("stock_movements", "audit_events")
_SAME_SHOP = ("product_aliases", "stock_movements")


def upgrade() -> None:
    op.create_table(
        "audit_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("shop_id", sa.Integer(), nullable=True),
        sa.Column("actor_user_id", sa.Integer(), nullable=True),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("entity_type", sa.String(length=32), nullable=False),
        sa.Column("entity_id", sa.Integer(), nullable=True),
        sa.Column("before", sa.JSON(), nullable=True),
        sa.Column("after", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["shop_id"], ["shops.id"], name=op.f("fk_audit_events_shop_id_shops")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_events")),
    )
    op.create_index("ix_audit_events_shop_entity", "audit_events", ["shop_id", "entity_type", "entity_id"])
    op.create_index("ix_audit_events_shop_id", "audit_events", ["shop_id", "id"])

    op.create_table(
        "products",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("shop_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("name_key", sa.String(length=160), nullable=False),
        sa.Column("sku", sa.String(length=32), nullable=True),
        sa.Column("category", sa.String(length=40), nullable=True),
        sa.Column("unit", sa.String(length=16), nullable=False),
        sa.Column("whole_units_only", sa.Boolean(), nullable=False),
        sa.Column("selling_price_paise", sa.BigInteger(), nullable=True),
        sa.Column("cost_price_paise", sa.BigInteger(), nullable=True),
        sa.Column("track_stock", sa.Boolean(), server_default=sa.text("1"), nullable=False),
        sa.Column("low_stock_threshold_milli", sa.BigInteger(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("1"), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "unit IN ('piece', 'packet', 'kg', 'g', 'litre', 'ml', 'dozen', 'bag', 'bottle', 'box')",
            name=op.f("ck_products_unit"),
        ),
        sa.CheckConstraint(
            "cost_price_paise IS NULL OR cost_price_paise >= 0", name=op.f("ck_products_cost_price")
        ),
        sa.CheckConstraint(
            "low_stock_threshold_milli IS NULL OR low_stock_threshold_milli >= 0",
            name=op.f("ck_products_low_stock_threshold"),
        ),
        sa.CheckConstraint(
            "selling_price_paise IS NULL OR selling_price_paise >= 0",
            name=op.f("ck_products_selling_price"),
        ),
        sa.ForeignKeyConstraint(["shop_id"], ["shops.id"], name=op.f("fk_products_shop_id_shops")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_products")),
        sa.UniqueConstraint("shop_id", "name_key", name=op.f("uq_products_shop_id_name_key")),
        sa.UniqueConstraint("shop_id", "sku", name=op.f("uq_products_shop_id_sku")),
    )

    op.create_table(
        "product_aliases",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("shop_id", sa.Integer(), nullable=False),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("alias", sa.String(length=80), nullable=False),
        sa.Column("normalized", sa.String(length=160), nullable=False),
        sa.Column("script", sa.String(length=16), nullable=False),
        sa.Column("language", sa.String(length=8), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "script IN ('latin', 'telugu', 'devanagari', 'mixed', 'other')",
            name=op.f("ck_product_aliases_script"),
        ),
        sa.ForeignKeyConstraint(
            ["product_id"], ["products.id"], name=op.f("fk_product_aliases_product_id_products")
        ),
        sa.ForeignKeyConstraint(["shop_id"], ["shops.id"], name=op.f("fk_product_aliases_shop_id_shops")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_product_aliases")),
        sa.UniqueConstraint(
            "product_id", "normalized", name=op.f("uq_product_aliases_product_id_normalized")
        ),
    )
    op.create_index("ix_product_aliases_lookup", "product_aliases", ["shop_id", "normalized"])

    op.create_table(
        "stock_movements",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("shop_id", sa.Integer(), nullable=False),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("quantity_delta_milli", sa.BigInteger(), nullable=False),
        sa.Column("counted_milli", sa.BigInteger(), nullable=True),
        sa.Column("reason", sa.String(length=200), nullable=True),
        sa.Column("reverses_id", sa.Integer(), nullable=True),
        sa.Column("idempotency_key", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "(kind = 'reversal') = (reverses_id IS NOT NULL)",
            name=op.f("ck_stock_movements_reversal_reference"),
        ),
        sa.CheckConstraint(
            "counted_milli IS NULL OR (kind = 'adjustment' AND counted_milli >= 0)",
            name=op.f("ck_stock_movements_counted"),
        ),
        sa.CheckConstraint(
            "kind != 'opening' OR quantity_delta_milli > 0", name=op.f("ck_stock_movements_opening_positive")
        ),
        sa.CheckConstraint(
            "kind IN ('opening', 'adjustment', 'reversal', 'purchase', 'sale')",
            name=op.f("ck_stock_movements_kind"),
        ),
        sa.CheckConstraint(
            "kind NOT IN ('adjustment', 'reversal') OR reason IS NOT NULL",
            name=op.f("ck_stock_movements_reason_required"),
        ),
        sa.CheckConstraint("quantity_delta_milli != 0", name=op.f("ck_stock_movements_nonzero")),
        sa.ForeignKeyConstraint(
            ["product_id"], ["products.id"], name=op.f("fk_stock_movements_product_id_products")
        ),
        sa.ForeignKeyConstraint(
            ["reverses_id"], ["stock_movements.id"], name=op.f("fk_stock_movements_reverses_id_stock_movements")
        ),
        sa.ForeignKeyConstraint(["shop_id"], ["shops.id"], name=op.f("fk_stock_movements_shop_id_shops")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_stock_movements")),
        sa.UniqueConstraint("reverses_id", name=op.f("uq_stock_movements_reverses_id")),
        sa.UniqueConstraint(
            "shop_id", "idempotency_key", name=op.f("uq_stock_movements_shop_id_idempotency_key")
        ),
    )
    op.create_index("ix_stock_movements_shop_product", "stock_movements", ["shop_id", "product_id", "id"])

    for table in _APPEND_ONLY:
        op.execute(
            f"CREATE TRIGGER trg_{table}_no_update BEFORE UPDATE ON {table} "
            f"BEGIN SELECT RAISE(ABORT, '{table} are append-only'); END"
        )
        op.execute(
            f"CREATE TRIGGER trg_{table}_no_delete BEFORE DELETE ON {table} "
            f"BEGIN SELECT RAISE(ABORT, '{table} are append-only'); END"
        )
    for table in _SAME_SHOP:
        op.execute(
            f"CREATE TRIGGER trg_{table}_same_shop BEFORE INSERT ON {table} "
            "WHEN (SELECT shop_id FROM products WHERE id = NEW.product_id) IS NOT NEW.shop_id "
            "BEGIN SELECT RAISE(ABORT, 'the product belongs to another shop'); END"
        )


def downgrade() -> None:
    # Dropping these tables would delete stock history and the audit log. Refuse while they hold
    # any rows; restore a pre-0006 backup instead.
    bind = op.get_bind()
    for table in ("products", "product_aliases", "stock_movements", "audit_events"):
        if bind.exec_driver_sql(f"SELECT 1 FROM {table} LIMIT 1").first() is not None:
            raise RuntimeError(
                f"Refusing to downgrade 0006: {table} has rows. Restore a database backup taken "
                "before 0006 instead."
            )
    for table in _SAME_SHOP:
        op.execute(f"DROP TRIGGER IF EXISTS trg_{table}_same_shop")
    for table in _APPEND_ONLY:
        op.execute(f"DROP TRIGGER IF EXISTS trg_{table}_no_delete")
        op.execute(f"DROP TRIGGER IF EXISTS trg_{table}_no_update")
    op.drop_index("ix_stock_movements_shop_product", table_name="stock_movements")
    op.drop_table("stock_movements")
    op.drop_index("ix_product_aliases_lookup", table_name="product_aliases")
    op.drop_table("product_aliases")
    op.drop_table("products")
    op.drop_index("ix_audit_events_shop_id", table_name="audit_events")
    op.drop_index("ix_audit_events_shop_entity", table_name="audit_events")
    op.drop_table("audit_events")
