"""Stock adjustment and movement models. Quantities are integer thousandths of the unit."""

from datetime import datetime
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.confirmation import Confirmation
from app.core.limits import DbId
from app.core.quantity import NonNegativeQuantityMilli, QuantityMilli, SignedQuantityMilli
from app.modules.products.schemas import ProductBrief


class AdjustmentInput(BaseModel):
    """`opening`: the first stock count (`quantity_milli`). `adjustment`: either a change
    (`delta_milli`, + or −) or the quantity physically counted (`counted_milli`), with a reason."""

    model_config = ConfigDict(extra="forbid")

    product_id: DbId
    kind: Literal["opening", "adjustment"]
    quantity_milli: QuantityMilli | None = None
    delta_milli: SignedQuantityMilli | None = None
    counted_milli: NonNegativeQuantityMilli | None = None
    reason: str | None = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def _one_quantity(self) -> Self:
        given = [n for n in ("quantity_milli", "delta_milli", "counted_milli") if getattr(self, n) is not None]
        if self.kind == "opening" and given != ["quantity_milli"]:
            raise ValueError("opening stock needs quantity_milli (and nothing else)")
        if self.kind == "adjustment" and given not in (["delta_milli"], ["counted_milli"]):
            raise ValueError("an adjustment needs exactly one of delta_milli or counted_milli")
        return self


class AdjustmentCommit(AdjustmentInput, Confirmation):
    pass


class MovementReversalInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(max_length=200)


class MovementReversalCommit(MovementReversalInput, Confirmation):
    pass


class StockPreviewOut(BaseModel):
    product: ProductBrief
    kind: str
    delta_milli: int
    counted_milli: int | None
    stock_before_milli: int
    stock_after_milli: int
    reason: str | None
    reverses_id: int | None = None


class MovementOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    product_id: int
    kind: str
    quantity_delta_milli: int
    counted_milli: int | None
    reason: str | None
    reverses_id: int | None
    reversed_by_id: int | None = None
    stock_after_milli: int | None = None
    created_at: datetime


class RecordMovementOut(BaseModel):
    movement: MovementOut
    stock_milli: int
    replayed: bool


class MovementHistoryOut(BaseModel):
    product: ProductBrief
    stock_milli: int
    movements: list[MovementOut]
