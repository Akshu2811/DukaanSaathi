"""Verified customer name aliases (Telugu, Hindi and English spellings).

Revision ID: 0003_customer_aliases
Revises: 0002_customers_ledger
Create Date: 2026-11-28

Only adds a table. Existing customers, their ids and every ledger row are left untouched.
Customers registered earlier with Telugu or Hindi canonical names keep them; the API flags
them (name_needs_review) until the shopkeeper confirms an English spelling.
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_customer_aliases"
down_revision: str | None = "0002_customers_ledger"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "customer_aliases",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("shop_id", sa.Integer(), nullable=False),
        sa.Column("customer_id", sa.Integer(), nullable=False),
        sa.Column("name_part", sa.String(length=8), nullable=False),
        sa.Column("alias", sa.String(length=50), nullable=False),
        sa.Column("normalized", sa.String(length=100), nullable=False),
        sa.Column("script", sa.String(length=16), nullable=False),
        sa.Column("language", sa.String(length=8), nullable=True),
        sa.Column("verified_at", sa.DateTime(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "name_part IN ('first', 'last')", name=op.f("ck_customer_aliases_name_part")
        ),
        sa.CheckConstraint(
            "script IN ('latin', 'telugu', 'devanagari', 'mixed', 'other')",
            name=op.f("ck_customer_aliases_script"),
        ),
        sa.ForeignKeyConstraint(
            ["customer_id"], ["customers.id"], name=op.f("fk_customer_aliases_customer_id_customers")
        ),
        sa.ForeignKeyConstraint(["shop_id"], ["shops.id"], name=op.f("fk_customer_aliases_shop_id_shops")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_customer_aliases")),
        sa.UniqueConstraint(
            "customer_id",
            "name_part",
            "normalized",
            name=op.f("uq_customer_aliases_customer_id_name_part_normalized"),
        ),
    )
    op.create_index(
        "ix_customer_aliases_lookup", "customer_aliases", ["shop_id", "name_part", "normalized"]
    )


def downgrade() -> None:
    op.drop_index("ix_customer_aliases_lookup", table_name="customer_aliases")
    op.drop_table("customer_aliases")
