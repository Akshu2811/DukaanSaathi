"""Unique shop names, enforced by the database (one claim per normalized name).

Revision ID: 0013_shop_name_keys
Revises: 0012_round2_same_shop_triggers
Create Date: 2026-12-10

Round 3, Module 4 correction. Adds one table, `shop_name_keys`, whose primary key is the
normalized shop name (spacing collapsed, case folded). `create-shop` inserts the claim in the same
transaction as the shop, so two commands running at once cannot both create a shop with the same
name: the second insert of the key fails in the database. The Round 2 `shops` table is not changed.

Backfill: every existing shop's name is claimed, oldest shop first. If an existing database already
has two shops with the same normalized name, only the oldest gets the claim; the others are kept as
they are (nothing is renamed or deleted). The downgrade drops the table: the claims are derived from
`shops.name`, so no business data is lost.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013_shop_name_keys"
down_revision: str | None = "0012_round2_same_shop_triggers"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _name_key(name: str) -> str:
    # The same rule as app.modules.auth.service.shop_name_key (kept here so the migration does not
    # depend on application code that may change later).
    return " ".join(name.split()).casefold()


def upgrade() -> None:
    op.create_table(
        "shop_name_keys",
        sa.Column("name_key", sa.String(length=100), nullable=False),
        sa.Column("shop_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["shop_id"], ["shops.id"], name=op.f("fk_shop_name_keys_shop_id_shops")),
        sa.PrimaryKeyConstraint("name_key", name=op.f("pk_shop_name_keys")),
        sa.UniqueConstraint("shop_id", name=op.f("uq_shop_name_keys_shop_id")),
    )
    conn = op.get_bind()
    seen: set[str] = set()
    rows = []
    for shop_id, name, created_at in conn.exec_driver_sql("SELECT id, name, created_at FROM shops ORDER BY id"):
        key = _name_key(name)
        if key and key not in seen:
            seen.add(key)
            rows.append({"name_key": key, "shop_id": shop_id, "created_at": created_at})
    for row in rows:  # created_at is copied as stored (the shop's own creation time)
        conn.execute(
            sa.text("INSERT INTO shop_name_keys (name_key, shop_id, created_at) VALUES (:name_key, :shop_id, :created_at)"),
            row,
        )


def downgrade() -> None:
    op.drop_table("shop_name_keys")
