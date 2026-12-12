"""Expense requests and responses. Money is integer paise."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.core.confirmation import Confirmation
from app.core.limits import CalendarDate
from app.core.money import PositivePaise

Category = Literal["rent", "electricity", "salary", "transport", "maintenance", "supplies", "other"]


class ExpenseInput(BaseModel):
    """An expense is money already paid: the method (cash or UPI, as the shopkeeper said it; UPI is
    not verified) is required and never assumed."""

    model_config = ConfigDict(extra="forbid")

    category: Category
    amount_paise: PositivePaise
    paid_method: Literal["cash", "upi"]
    spent_on: CalendarDate | None = None  # default: today in the business timezone; never future
    note: str | None = Field(default=None, max_length=200)


class ExpenseCommit(ExpenseInput, Confirmation):
    pass


class ExpenseReversalInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(max_length=200)


class ExpenseReversalCommit(ExpenseReversalInput, Confirmation):
    pass


class ExpensePreviewOut(BaseModel):
    category: Category
    amount_paise: int
    paid_method: Literal["cash", "upi"]
    spent_on: date
    note: str | None


class ExpenseOut(BaseModel):
    id: int
    kind: Literal["expense", "reversal"]
    category: Category
    amount_paise: int
    paid_method: Literal["cash", "upi"]
    spent_on: date
    note: str | None
    reverses_id: int | None
    reversed_by_id: int | None
    reason: str | None
    created_at: datetime


class ExpenseResultOut(BaseModel):
    expense: ExpenseOut
    replayed: bool


class ExpenseReversalPreviewOut(BaseModel):
    original: ExpenseOut
    reason: str
