"""The append-only ledger.

Every row is one confirmed business event: a sale, a repayment, or a reversal of an
earlier row. Rows are never updated or deleted (database triggers enforce this; see
migration 0002). A reversal stores the negated amounts of the row it reverses, so plain
SUMs over any period come out net of corrections.

A customer's balance is SUM(balance_delta_paise):
- a sale adds its credit portion,
- a repayment subtracts its amount,
- a reversal negates the original delta.
"""

from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, UTCDateTime

if TYPE_CHECKING:
    from app.modules.customers.models import Customer


class TransactionKind(StrEnum):
    SALE = "sale"
    REPAYMENT = "repayment"
    REVERSAL = "reversal"


class LedgerTransaction(Base):
    __tablename__ = "transactions"
    __table_args__ = (
        UniqueConstraint("shop_id", "idempotency_key"),
        # A transaction can be reversed at most once.
        UniqueConstraint("reverses_id"),
        Index("ix_transactions_shop_customer", "shop_id", "customer_id"),
        Index("ix_transactions_shop_occurred", "shop_id", "occurred_at"),
        CheckConstraint("kind IN ('sale', 'repayment', 'reversal')", name="kind"),
        CheckConstraint(
            "kind != 'sale' OR ("
            "total_paise > 0 AND cash_paise >= 0 AND credit_paise >= 0 "
            "AND repayment_paise = 0 AND balance_delta_paise = credit_paise "
            "AND reverses_id IS NULL)",
            name="sale_amounts",
        ),
        CheckConstraint(
            "kind != 'repayment' OR ("
            "repayment_paise > 0 AND customer_id IS NOT NULL "
            "AND total_paise = 0 AND cash_paise = 0 AND credit_paise = 0 "
            "AND balance_delta_paise = -repayment_paise AND reverses_id IS NULL)",
            name="repayment_amounts",
        ),
        CheckConstraint(
            "kind != 'reversal' OR (reverses_id IS NOT NULL AND reason IS NOT NULL)",
            name="reversal_reference",
        ),
        CheckConstraint("cash_paise + credit_paise = total_paise", name="sale_split"),
        CheckConstraint("credit_paise = 0 OR customer_id IS NOT NULL", name="credit_customer"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id"))
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"))
    kind: Mapped[str] = mapped_column(String(16))

    total_paise: Mapped[int] = mapped_column(BigInteger, default=0)
    cash_paise: Mapped[int] = mapped_column(BigInteger, default=0)
    credit_paise: Mapped[int] = mapped_column(BigInteger, default=0)
    repayment_paise: Mapped[int] = mapped_column(BigInteger, default=0)
    balance_delta_paise: Mapped[int] = mapped_column(BigInteger, default=0)

    note: Mapped[str | None] = mapped_column(String(200))
    reverses_id: Mapped[int | None] = mapped_column(ForeignKey("transactions.id"))
    reason: Mapped[str | None] = mapped_column(String(200))
    idempotency_key: Mapped[str | None] = mapped_column(String(64))

    occurred_at: Mapped[datetime] = mapped_column(UTCDateTime())
    created_at: Mapped[datetime] = mapped_column(UTCDateTime())

    customer: Mapped["Customer | None"] = relationship(lazy="joined")
