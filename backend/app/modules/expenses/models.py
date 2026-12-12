"""Expenses: money the shop paid out for running costs (rent, electricity, salary, ...).

An expense row is a confirmed event and is never updated or deleted (triggers, migration 0009).
A correction is a reversal row with the negated amount, so plain SUMs come out net of
corrections, like the ledger and purchases.

An expense is money already paid, in cash or UPI, as the shopkeeper said it (UPI is declared,
never verified; the method is never assumed). Unpaid bills are out of scope, like supplier
accounts. Stock bought for resale is a purchase, not an expense.

The category is one of a fixed list (CATEGORIES) so reports can group it; the note keeps the
detail ("April rent", "helper Raju").
"""

from datetime import date, datetime

from sqlalchemy import BigInteger, CheckConstraint, Date, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, UTCDateTime

CATEGORIES = ("rent", "electricity", "salary", "transport", "maintenance", "supplies", "other")
_CATEGORY_SQL = ", ".join(f"'{c}'" for c in CATEGORIES)


class Expense(Base):
    __tablename__ = "expenses"
    __table_args__ = (
        UniqueConstraint("shop_id", "idempotency_key"),
        UniqueConstraint("reverses_id"),
        Index("ix_expenses_shop_date", "shop_id", "spent_on", "id"),
        CheckConstraint("kind IN ('expense', 'reversal')", name="kind"),
        CheckConstraint(f"category IN ({_CATEGORY_SQL})", name="category"),
        CheckConstraint("paid_method IN ('cash', 'upi')", name="paid_method"),
        CheckConstraint(
            "kind != 'expense' OR (amount_paise > 0 AND reverses_id IS NULL AND reason IS NULL)",
            name="expense_amount",
        ),
        CheckConstraint(
            "kind != 'reversal' OR (amount_paise < 0 AND reverses_id IS NOT NULL AND reason IS NOT NULL)",
            name="reversal_amount",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id"))
    kind: Mapped[str] = mapped_column(String(16))
    category: Mapped[str] = mapped_column(String(16))
    amount_paise: Mapped[int] = mapped_column(BigInteger)
    paid_method: Mapped[str] = mapped_column(String(8))
    spent_on: Mapped[date] = mapped_column(Date)
    note: Mapped[str | None] = mapped_column(String(200))
    reverses_id: Mapped[int | None] = mapped_column(ForeignKey("expenses.id"))
    reason: Mapped[str | None] = mapped_column(String(200))
    idempotency_key: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime())
