"""Stock movements: the append-only history of every stock change (Round 3, migration 0006).

A product's stock on hand is SUM(quantity_delta_milli) over its movements. Nothing else
stores stock, so the history and the number shown can never disagree. Rows are never
updated or deleted (triggers enforce this); a correction is a new movement, and undoing a
movement is a `reversal` row that points at it (each movement can be reversed once).

Kinds:
- opening: the first stock count of a product (only when it has no movements yet)
- adjustment: a manual correction (counted stock, damage, loss, found stock); needs a reason
- reversal: undoes one earlier movement; needs a reason
- purchase / sale: reserved for Round 3 Module 2, which links them to purchase and sale
  lines. They are allowed by the CHECK constraint now because SQLite cannot change a CHECK
  constraint without rebuilding this append-only table.

A trigger also refuses a movement whose product belongs to another shop.
"""

from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, UTCDateTime

MOVEMENT_KINDS = ("opening", "adjustment", "reversal", "purchase", "sale")


class StockMovement(Base):
    __tablename__ = "stock_movements"
    __table_args__ = (
        UniqueConstraint("shop_id", "idempotency_key"),
        UniqueConstraint("reverses_id"),
        Index("ix_stock_movements_shop_product", "shop_id", "product_id", "id"),
        CheckConstraint(
            "kind IN ('opening', 'adjustment', 'reversal', 'purchase', 'sale')", name="kind"
        ),
        CheckConstraint("quantity_delta_milli != 0", name="nonzero"),
        CheckConstraint("kind != 'opening' OR quantity_delta_milli > 0", name="opening_positive"),
        CheckConstraint(
            "kind NOT IN ('adjustment', 'reversal') OR reason IS NOT NULL", name="reason_required"
        ),
        CheckConstraint(
            "(kind = 'reversal') = (reverses_id IS NOT NULL)", name="reversal_reference"
        ),
        CheckConstraint(
            "counted_milli IS NULL OR (kind = 'adjustment' AND counted_milli >= 0)", name="counted"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id"))
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    kind: Mapped[str] = mapped_column(String(16))
    quantity_delta_milli: Mapped[int] = mapped_column(BigInteger)
    # For an adjustment made from a physical count: the quantity that was counted.
    counted_milli: Mapped[int | None] = mapped_column(BigInteger)
    reason: Mapped[str | None] = mapped_column(String(200))
    reverses_id: Mapped[int | None] = mapped_column(ForeignKey("stock_movements.id"))
    idempotency_key: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime())
