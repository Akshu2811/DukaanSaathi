"""Product lines of a ledger sale (Round 3 Module 2).

The ledger's `transactions` table is unchanged: a sale still records its total and its cash /
UPI / credit split there. Sale lines say which products the sale contained and link to the
stock movements the sale made. They are append-only (triggers, migration 0007); reversing the
sale in the ledger adds reversal movements that put the stock back.
"""

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Index, Integer
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class SaleLine(Base):
    __tablename__ = "sale_lines"
    __table_args__ = (
        Index("ix_sale_lines_transaction", "transaction_id"),
        Index("ix_sale_lines_shop_product", "shop_id", "product_id"),
        CheckConstraint("quantity_milli > 0", name="quantity"),
        CheckConstraint("line_total_paise > 0", name="line_total"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id"))
    transaction_id: Mapped[int] = mapped_column(ForeignKey("transactions.id"))
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    quantity_milli: Mapped[int] = mapped_column(BigInteger)
    line_total_paise: Mapped[int] = mapped_column(BigInteger)
    movement_id: Mapped[int | None] = mapped_column(ForeignKey("stock_movements.id"), unique=True)
