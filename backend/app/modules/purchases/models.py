"""Purchases: stock the shop bought from a supplier.

A purchase row is a confirmed event and is never updated or deleted (triggers, migration
0007). A correction is a reversal row with the negated amounts, so plain SUMs come out net of
corrections, like the ledger. The supplier is free text: supplier accounts and later supplier
payments are out of scope (approved decision 3); only the amount paid at purchase time and the
amount left outstanding are recorded.

payment_status follows from the amounts: paid (paid = total), partial (0 < paid < total) or
unpaid (paid = 0). A paid amount always has its method (cash or UPI) as the shopkeeper said it;
UPI is declared, never verified.
"""

from datetime import date, datetime

from sqlalchemy import BigInteger, CheckConstraint, Date, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, UTCDateTime

PAYMENT_STATUSES = ("paid", "partial", "unpaid")


class Purchase(Base):
    __tablename__ = "purchases"
    __table_args__ = (
        UniqueConstraint("shop_id", "idempotency_key"),
        UniqueConstraint("reverses_id"),
        Index("ix_purchases_shop_date", "shop_id", "purchased_on", "id"),
        CheckConstraint("kind IN ('purchase', 'reversal')", name="kind"),
        CheckConstraint(
            "kind != 'purchase' OR (total_paise > 0 AND paid_paise >= 0 AND paid_paise <= total_paise "
            "AND reverses_id IS NULL AND reason IS NULL)",
            name="purchase_amounts",
        ),
        CheckConstraint(
            "kind != 'reversal' OR (total_paise < 0 AND paid_paise <= 0 AND paid_paise >= total_paise "
            "AND reverses_id IS NOT NULL AND reason IS NOT NULL)",
            name="reversal_amounts",
        ),
        CheckConstraint(
            "payment_status = CASE WHEN paid_paise = 0 THEN 'unpaid' "
            "WHEN paid_paise = total_paise THEN 'paid' ELSE 'partial' END",
            name="payment_status",
        ),
        CheckConstraint(
            "(paid_paise = 0) = (paid_method IS NULL) AND (paid_method IS NULL OR paid_method IN ('cash', 'upi'))",
            name="paid_method",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id"))
    kind: Mapped[str] = mapped_column(String(16))
    supplier_name: Mapped[str | None] = mapped_column(String(80))
    purchased_on: Mapped[date] = mapped_column(Date)
    total_paise: Mapped[int] = mapped_column(BigInteger)
    paid_paise: Mapped[int] = mapped_column(BigInteger)
    paid_method: Mapped[str | None] = mapped_column(String(8))
    payment_status: Mapped[str] = mapped_column(String(8))
    note: Mapped[str | None] = mapped_column(String(200))
    reverses_id: Mapped[int | None] = mapped_column(ForeignKey("purchases.id"))
    reason: Mapped[str | None] = mapped_column(String(200))
    idempotency_key: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime())

    lines: Mapped[list["PurchaseLine"]] = relationship(
        order_by="PurchaseLine.id", lazy="selectin", back_populates="purchase"
    )

    @property
    def outstanding_paise(self) -> int:
        return self.total_paise - self.paid_paise


class PurchaseLine(Base):
    """One product in a purchase. movement_id is the stock movement it created (NULL for a
    product that does not track stock)."""

    __tablename__ = "purchase_lines"
    __table_args__ = (
        Index("ix_purchase_lines_purchase", "purchase_id"),
        Index("ix_purchase_lines_shop_product", "shop_id", "product_id"),
        CheckConstraint("quantity_milli > 0", name="quantity"),
        CheckConstraint("line_total_paise > 0", name="line_total"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id"))
    purchase_id: Mapped[int] = mapped_column(ForeignKey("purchases.id"))
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    quantity_milli: Mapped[int] = mapped_column(BigInteger)
    line_total_paise: Mapped[int] = mapped_column(BigInteger)
    movement_id: Mapped[int | None] = mapped_column(ForeignKey("stock_movements.id"), unique=True)

    purchase: Mapped[Purchase] = relationship(back_populates="lines")
