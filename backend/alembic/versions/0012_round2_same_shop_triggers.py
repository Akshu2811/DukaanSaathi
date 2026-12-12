"""Same-shop checks on two Round 2 tables (L6).

Revision ID: 0012_round2_same_shop_triggers
Revises: 0011_users_sessions
Create Date: 2026-12-10

Round 3, Module 4 (approved by the user 2026-12-10). Adds three BEFORE INSERT triggers and
nothing else: no table is rebuilt or altered, and existing rows are not touched (a trigger only
checks rows inserted after it exists). Before this, only the service code checked these rules.

- `transactions`: the customer of a new row must belong to the row's shop;
- `transactions`: the row a reversal reverses must belong to the same shop;
- `customer_aliases`: the customer of a new alias must belong to the alias's shop.

`pending_actions` is deliberately left without a trigger (decision Option C). The downgrade drops
the three triggers only.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0012_round2_same_shop_triggers"
down_revision: str | None = "0011_users_sessions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TRIGGERS = ("trg_transactions_same_shop_customer", "trg_transactions_same_shop_reversal", "trg_customer_aliases_same_shop")


def upgrade() -> None:
    op.execute(
        "CREATE TRIGGER trg_transactions_same_shop_customer BEFORE INSERT ON transactions "
        "WHEN NEW.customer_id IS NOT NULL AND "
        "(SELECT shop_id FROM customers WHERE id = NEW.customer_id) IS NOT NEW.shop_id "
        "BEGIN SELECT RAISE(ABORT, 'the customer belongs to another shop'); END"
    )
    op.execute(
        "CREATE TRIGGER trg_transactions_same_shop_reversal BEFORE INSERT ON transactions "
        "WHEN NEW.reverses_id IS NOT NULL AND "
        "(SELECT shop_id FROM transactions WHERE id = NEW.reverses_id) IS NOT NEW.shop_id "
        "BEGIN SELECT RAISE(ABORT, 'the reversed transaction belongs to another shop'); END"
    )
    op.execute(
        "CREATE TRIGGER trg_customer_aliases_same_shop BEFORE INSERT ON customer_aliases "
        "WHEN (SELECT shop_id FROM customers WHERE id = NEW.customer_id) IS NOT NEW.shop_id "
        "BEGIN SELECT RAISE(ABORT, 'the alias belongs to another shop'); END"
    )


def downgrade() -> None:
    for name in reversed(TRIGGERS):
        op.execute(f"DROP TRIGGER IF EXISTS {name}")
