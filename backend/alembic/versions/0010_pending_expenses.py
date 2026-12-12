"""Pending expenses: expenses proposed in the chat, waiting for an explicit yes.

Revision ID: 0010_pending_expenses
Revises: 0009_expenses
Create Date: 2026-12-10

Round 3, Module 3. Adds the `pending_expenses` table, its partial unique index and triggers, and
one trigger on the Round 3 `pending_purchases` table (a new trigger only: the table is not
rebuilt or altered). The Round 2 `pending_actions` table is left untouched.

Triggers:
- a pending expense is refused while the conversation has a pending sale / repayment
  (pending_actions) or a pending purchase;
- a pending purchase is refused while the conversation has a pending expense;
- the row must belong to the same shop as its conversation.
A pending sale or repayment beside an open purchase or expense preview is prevented by the app
(turns are serialized and every preview creator supersedes the others), not by a trigger: by
decision (Option C) the Round 2 table gets no trigger.

Rows change status, so the table is not append-only. The downgrade refuses while it has rows.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010_pending_expenses"
down_revision: str | None = "0009_expenses"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "pending_expenses",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("shop_id", sa.Integer(), nullable=False),
        sa.Column("conversation_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("preview", sa.JSON(), nullable=False),
        sa.Column("idempotency_key", sa.String(length=64), nullable=False),
        sa.Column("expense_id", sa.Integer(), nullable=True),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("resolved_at", sa.DateTime(), nullable=True),
        sa.CheckConstraint(
            "status IN ('pending', 'confirmed', 'cancelled', 'expired', 'superseded', 'failed')",
            name=op.f("ck_pending_expenses_status"),
        ),
        sa.CheckConstraint(
            "(status = 'confirmed' AND expense_id IS NOT NULL) "
            "OR (status <> 'confirmed' AND expense_id IS NULL)",
            name=op.f("ck_pending_expenses_confirmed_has_expense"),
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"], ["conversations.id"], name=op.f("fk_pending_expenses_conversation_id_conversations")
        ),
        sa.ForeignKeyConstraint(["expense_id"], ["expenses.id"], name=op.f("fk_pending_expenses_expense_id_expenses")),
        sa.ForeignKeyConstraint(["shop_id"], ["shops.id"], name=op.f("fk_pending_expenses_shop_id_shops")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_pending_expenses")),
        sa.UniqueConstraint("expense_id", name=op.f("uq_pending_expenses_expense_id")),
        sa.UniqueConstraint("shop_id", "idempotency_key", name=op.f("uq_pending_expenses_shop_id_idempotency_key")),
    )
    op.create_index(
        "uq_pending_expenses_one_live",
        "pending_expenses",
        ["conversation_id"],
        unique=True,
        sqlite_where=sa.text("status = 'pending'"),
    )
    op.execute(
        "CREATE TRIGGER trg_pending_expenses_one_open_preview BEFORE INSERT ON pending_expenses "
        "WHEN NEW.status = 'pending' AND (EXISTS (SELECT 1 FROM pending_actions "
        "WHERE conversation_id = NEW.conversation_id AND status = 'pending') OR EXISTS (SELECT 1 FROM "
        "pending_purchases WHERE conversation_id = NEW.conversation_id AND status = 'pending')) "
        "BEGIN SELECT RAISE(ABORT, 'the conversation already has an open preview'); END"
    )
    op.execute(
        "CREATE TRIGGER trg_pending_expenses_same_shop BEFORE INSERT ON pending_expenses "
        "WHEN (SELECT shop_id FROM conversations WHERE id = NEW.conversation_id) IS NOT NEW.shop_id "
        "BEGIN SELECT RAISE(ABORT, 'the pending expense belongs to another shop'); END"
    )
    op.execute(
        "CREATE TRIGGER trg_pending_purchases_no_open_expense BEFORE INSERT ON pending_purchases "
        "WHEN NEW.status = 'pending' AND EXISTS (SELECT 1 FROM pending_expenses "
        "WHERE conversation_id = NEW.conversation_id AND status = 'pending') "
        "BEGIN SELECT RAISE(ABORT, 'the conversation already has an open expense preview'); END"
    )


def downgrade() -> None:
    conn = op.get_bind()
    if conn.exec_driver_sql("SELECT 1 FROM pending_expenses LIMIT 1").first() is not None:
        raise RuntimeError(
            "Refusing to downgrade 0010: pending_expenses has rows. Restore a database backup taken "
            "before 0010 instead."
        )
    op.execute("DROP TRIGGER IF EXISTS trg_pending_purchases_no_open_expense")
    op.execute("DROP TRIGGER IF EXISTS trg_pending_expenses_same_shop")
    op.execute("DROP TRIGGER IF EXISTS trg_pending_expenses_one_open_preview")
    op.drop_index("uq_pending_expenses_one_live", table_name="pending_expenses")
    op.drop_table("pending_expenses")
