"""Purchase requests and responses. Money is integer paise; quantities are integer thousandths."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.core.confirmation import Confirmation
from app.core.limits import CalendarDate, StrictDbId
from app.core.money import Paise, PositivePaise
from app.core.quantity import QuantityMilli
from app.modules.products.schemas import ProductBrief


class LineIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: StrictDbId
    quantity_milli: QuantityMilli
    line_total_paise: PositivePaise


class PurchaseInput(BaseModel):
    """`paid_paise` is what was paid to the supplier now (0 = unpaid). A paid amount needs its
    method (cash or UPI, as the shopkeeper said; UPI is not verified). `total_paise` is optional:
    when sent it must equal the sum of the lines."""

    model_config = ConfigDict(extra="forbid")

    lines: list[LineIn] = Field(min_length=1, max_length=50)
    total_paise: PositivePaise | None = None
    paid_paise: Paise
    paid_method: Literal["cash", "upi"] | None = None
    supplier_name: str | None = Field(default=None, max_length=80)
    purchased_on: CalendarDate | None = None  # default: today in the business timezone; never future
    note: str | None = Field(default=None, max_length=200)


class PurchaseCommit(PurchaseInput, Confirmation):
    pass


class PurchaseReversalInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(max_length=200)


class PurchaseReversalCommit(PurchaseReversalInput, Confirmation):
    pass


class LinePreviewOut(BaseModel):
    product: ProductBrief
    quantity_milli: int
    line_total_paise: int
    track_stock: bool
    stock_before_milli: int | None
    stock_after_milli: int | None


class PurchasePreviewOut(BaseModel):
    supplier_name: str | None
    purchased_on: date
    total_paise: int
    paid_paise: int
    paid_method: str | None
    payment_status: Literal["paid", "partial", "unpaid"]
    outstanding_paise: int
    note: str | None
    lines: list[LinePreviewOut]


class PurchaseLineOut(BaseModel):
    id: int
    product: ProductBrief
    quantity_milli: int
    line_total_paise: int
    movement_id: int | None


class PurchaseOut(BaseModel):
    id: int
    kind: Literal["purchase", "reversal"]
    supplier_name: str | None
    purchased_on: date
    total_paise: int
    paid_paise: int
    paid_method: str | None
    payment_status: str
    outstanding_paise: int
    note: str | None
    reverses_id: int | None
    reversed_by_id: int | None
    reason: str | None
    created_at: datetime
    lines: list[PurchaseLineOut]


class PurchaseResultOut(BaseModel):
    purchase: PurchaseOut
    replayed: bool


class PurchaseReversalPreviewOut(BaseModel):
    original: PurchaseOut
    lines: list[LinePreviewOut]  # stock before and after the reversal takes the goods back out
