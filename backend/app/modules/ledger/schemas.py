"""Ledger request and response models.

Every write is a two-step flow:
1. POST .../preview validates the request and returns exactly what would be saved.
   Nothing is written.
2. POST ... with "confirmed": true and a client-generated idempotency_key saves it.
   Retrying with the same key returns the original transaction instead of saving twice.
"""

from datetime import datetime
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, model_validator

from app.core.money import Paise, PositivePaise
from app.modules.customers.schemas import CustomerBrief

IdempotencyKey = str
PaymentMethodIn = Literal["cash", "upi"]


class _Confirmation(BaseModel):
    confirmed: StrictBool
    idempotency_key: IdempotencyKey = Field(
        min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$"
    )

    @model_validator(mode="after")
    def _must_be_confirmed(self) -> Self:
        if self.confirmed is not True:
            raise ValueError("confirmed must be true; use the preview endpoint to check first")
        return self


class SaleInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Optional: a walk-in cash sale has no customer. Credit always needs one.
    customer_id: StrictInt | None = None
    total_paise: Paise
    cash_paise: Paise
    # Declared by the shopkeeper as paid by UPI (not verified). Optional for older clients.
    upi_paise: Paise = 0
    # Optional cross-check. If sent, it must equal total_paise - cash_paise - upi_paise.
    credit_paise: Paise | None = None
    note: str | None = Field(default=None, max_length=200)
    # Required when another customer has the same full name: the shopkeeper has checked
    # the code and mobile and confirmed this is the right customer.
    identity_confirmed: StrictBool = False


class SaleCommit(SaleInput, _Confirmation):
    pass


class RepaymentInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    customer_id: StrictInt
    amount_paise: PositivePaise
    # How the customer paid. Optional for older clients, which only recorded cash.
    method: PaymentMethodIn = "cash"
    note: str | None = Field(default=None, max_length=200)
    identity_confirmed: StrictBool = False


class RepaymentCommit(RepaymentInput, _Confirmation):
    pass


class ReversalInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(max_length=200)


class ReversalCommit(ReversalInput, _Confirmation):
    pass


class TransactionOut(BaseModel):
    id: int
    kind: str
    customer: CustomerBrief | None
    total_paise: int
    cash_paise: int
    upi_paise: int
    credit_paise: int
    repayment_paise: int
    # 'cash' / 'upi' on repayments and their reversals; null for sales.
    repayment_method: str | None
    balance_delta_paise: int
    note: str | None
    reason: str | None
    reverses_id: int | None
    reversed_by_id: int | None
    occurred_at: datetime
    created_at: datetime


class LedgerEntryOut(TransactionOut):
    balance_after_paise: int


class SalePreviewOut(BaseModel):
    customer: CustomerBrief | None
    total_paise: int
    cash_paise: int
    upi_paise: int
    credit_paise: int
    note: str | None
    balance_before_paise: int | None
    balance_after_paise: int | None


class RepaymentPreviewOut(BaseModel):
    customer: CustomerBrief
    amount_paise: int
    method: str
    note: str | None
    balance_before_paise: int
    balance_after_paise: int


class ReversalPreviewOut(BaseModel):
    original: TransactionOut
    balance_before_paise: int | None
    balance_after_paise: int | None


class RecordResultOut(BaseModel):
    transaction: TransactionOut
    customer_balance_paise: int | None
    # True when this idempotency_key was already used and the original row is returned.
    replayed: bool


class CustomerLedgerOut(BaseModel):
    customer: CustomerBrief
    balance_paise: int
    entries: list[LedgerEntryOut]
