"""Ledger request and response models.

Every write is a two-step flow:
1. POST .../preview validates the request and returns exactly what would be saved.
   Nothing is written.
2. POST ... with "confirmed": true and a client-generated idempotency_key saves it.
   Retrying with the same key returns the original transaction instead of saving twice.
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool

from app.core.confirmation import Confirmation as _Confirmation
from app.core.limits import StrictDbId
from app.core.money import Paise, PositivePaise
from app.core.quantity import QuantityMilli
from app.modules.customers.schemas import CustomerBrief
from app.modules.products.schemas import ProductBrief

PaymentMethodIn = Literal["cash", "upi"]


class SaleLineIn(BaseModel):
    """Round 3 Module 2: one product in a sale. Quantity in thousandths of the product's unit."""

    model_config = ConfigDict(extra="forbid")

    product_id: StrictDbId
    quantity_milli: QuantityMilli
    line_total_paise: PositivePaise


class SaleLineOut(BaseModel):
    product: ProductBrief
    quantity_milli: int
    line_total_paise: int
    track_stock: bool
    stock_before_milli: int | None = None
    stock_after_milli: int | None = None
    movement_id: int | None = None


class SaleInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Optional: a walk-in cash sale has no customer. Credit always needs one.
    customer_id: StrictDbId | None = None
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
    # Round 3 Module 2, optional: the products sold. Their totals must add up to total_paise.
    # Left out (or null), the sale is exactly a Round 2 sale.
    lines: list[SaleLineIn] | None = Field(default=None, min_length=1, max_length=50)


class SaleCommit(SaleInput, _Confirmation):
    pass


class RepaymentInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    customer_id: StrictDbId
    amount_paise: PositivePaise
    # How the customer paid: always stated by the shopkeeper. Never defaulted (QA D-01, Day 2);
    # a request without it, or with any other value, is refused with 422.
    method: PaymentMethodIn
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
    # Round 3 Module 2: left out of the response entirely for a sale without lines, so a Round 2
    # sale's preview is byte-for-byte what it was.
    lines: list[SaleLineOut] | None = Field(default=None, exclude_if=lambda v: v is None)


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
    # Round 3 Module 2: the product lines of a sale that has them; left out otherwise, so Round 2
    # responses are unchanged.
    sale_lines: list[SaleLineOut] | None = Field(default=None, exclude_if=lambda v: v is None)


class CustomerLedgerOut(BaseModel):
    customer: CustomerBrief
    balance_paise: int
    entries: list[LedgerEntryOut]
