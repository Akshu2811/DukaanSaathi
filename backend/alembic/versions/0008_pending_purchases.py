"""Pending purchases: purchases proposed in the chat, waiting for an explicit yes.

Revision ID: 0008_pending_purchases
Revises: 0007_purchases_sale_lines
Create Date: 2026-12-10

Round 3, Module 2 (chat purchases, approved as "Option B"). Only adds one table, its indexes and
triggers. The Round 2 `pending_actions` table is NOT rebuilt or altered, and every existing table
and row is left untouched (a test upgrades a populated 0007 database and compares every row).

Rules, the same as `pending_actions`:
- status pending / confirmed / cancelled / expired / superseded / failed;
- confirmed <=> purchase_id IS NOT NULL (the purchase it saved), and a purchase is linked once;
- at most one pending row per conversation (partial unique index).

Triggers (on the new table only; `pending_actions` gets none):
- a pending purchase cannot be inserted while the same conversation has a pending sale or
  repayment in `pending_actions`: a conversation never has two open previews. The code also
  supersedes the other table's live preview before creating one, in the same transaction;
- the row must belong to the same shop as its conversation.

Rows change status (pending -> confirmed, ...), so the table is not append-only. The downgrade
refuses while it has rows.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008_pending_purchases"
down_revision: str | None = "0007_purchases_sale_lines"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "pending_purchases",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("shop_id", sa.Integer(), nullable=False),
        sa.Column("conversation_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("preview", sa.JSON(), nullable=False),
        sa.Column("idempotency_key", sa.String(length=64), nullable=False),
        sa.Column("purchase_id", sa.Integer(), nullable=True),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("resolved_at", sa.DateTime(), nullable=True),
        sa.CheckConstraint(
            "status IN ('pending', 'confirmed', 'cancelled', 'expired', 'superseded', 'failed')",
            name=op.f("ck_pending_purchases_status"),
        ),
        sa.CheckConstraint(
            "(status = 'confirmed' AND purchase_id IS NOT NULL) "
            "OR (status <> 'confirmed' AND purchase_id IS NULL)",
            name=op.f("ck_pending_purchases_confirmed_has_purchase"),
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"], ["conversations.id"], name=op.f("fk_pending_purchases_conversation_id_conversations")
        ),
        sa.ForeignKeyConstraint(["purchase_id"], ["purchases.id"], name=op.f("fk_pending_purchases_purchase_id_purchases")),
        sa.ForeignKeyConstraint(["shop_id"], ["shops.id"], name=op.f("fk_pending_purchases_shop_id_shops")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_pending_purchases")),
        sa.UniqueConstraint("purchase_id", name=op.f("uq_pending_purchases_purchase_id")),
        sa.UniqueConstraint(
            "shop_id", "idempotency_key", name=op.f("uq_pending_purchases_shop_id_idempotency_key")
        ),
    )
    op.create_index(
        "uq_pending_purchases_one_live",
        "pending_purchases",
        ["conversation_id"],
        unique=True,
        sqlite_where=sa.text("status = 'pending'"),
    )
    op.execute(
        "CREATE TRIGGER trg_pending_purchases_one_open_preview BEFORE INSERT ON pending_purchases "
        "WHEN NEW.status = 'pending' AND EXISTS (SELECT 1 FROM pending_actions "
        "WHERE conversation_id = NEW.conversation_id AND status = 'pending') "
        "BEGIN SELECT RAISE(ABORT, 'the conversation already has an open sale or repayment preview'); END"
    )
    op.execute(
        "CREATE TRIGGER trg_pending_purchases_same_shop BEFORE INSERT ON pending_purchases "
        "WHEN (SELECT shop_id FROM conversations WHERE id = NEW.conversation_id) IS NOT NEW.shop_id "
        "BEGIN SELECT RAISE(ABORT, 'the pending purchase belongs to another shop'); END"
    )


def downgrade() -> None:
    conn = op.get_bind()
    if conn.exec_driver_sql("SELECT 1 FROM pending_purchases LIMIT 1").first() is not None:
        raise RuntimeError(
            "Refusing to downgrade 0008: pending_purchases has rows. Restore a database backup taken "
            "before 0008 instead."
        )
    op.execute("DROP TRIGGER IF EXISTS trg_pending_purchases_same_shop")
    op.execute("DROP TRIGGER IF EXISTS trg_pending_purchases_one_open_preview")
    op.drop_index("uq_pending_purchases_one_live", table_name="pending_purchases")
    op.drop_table("pending_purchases")
