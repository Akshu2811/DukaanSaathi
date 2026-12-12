"""Product request and response models. Prices are integer paise; quantities are integer
thousandths of the product's unit (`*_milli`, see app/core/quantity.py)."""

from datetime import datetime
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StrictBool, model_validator

from app.core.money import Paise
from app.core.quantity import NonNegativeQuantityMilli

Unit = Literal["piece", "packet", "kg", "g", "litre", "ml", "dozen", "bag", "bottle", "box"]
StockStatus = Literal["ok", "low", "out", "untracked"]


class ProductCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(max_length=200)
    sku: str | None = Field(default=None, max_length=64)
    category: str | None = Field(default=None, max_length=40)
    unit: Unit
    # None: decided by the unit (packets and pieces are whole; kg and litres are not).
    whole_units_only: StrictBool | None = None
    selling_price_paise: Paise | None = None
    cost_price_paise: Paise | None = None
    track_stock: StrictBool = True
    low_stock_threshold_milli: NonNegativeQuantityMilli | None = None


class ProductUpdate(BaseModel):
    """Only the fields sent are changed. Send null to clear an optional field."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, max_length=200)
    sku: str | None = Field(default=None, max_length=64)
    category: str | None = Field(default=None, max_length=40)
    unit: Unit | None = None
    whole_units_only: StrictBool | None = None
    selling_price_paise: Paise | None = None
    cost_price_paise: Paise | None = None
    track_stock: StrictBool | None = None
    low_stock_threshold_milli: NonNegativeQuantityMilli | None = None
    is_active: StrictBool | None = None

    @model_validator(mode="after")
    def _required_fields_not_null(self) -> Self:
        for name in ("name", "unit", "whole_units_only", "track_stock", "is_active"):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        return self


class ProductAliasCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    alias: str = Field(max_length=200)
    confirmed: StrictBool

    @model_validator(mode="after")
    def _must_be_confirmed(self) -> Self:
        if self.confirmed is not True:
            raise ValueError("confirmed must be true; aliases are only saved after confirmation")
        return self


class ProductAliasOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    alias: str
    script: str
    language: str | None
    created_at: datetime


class ProductBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    unit: Unit


class ProductOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    sku: str | None
    category: str | None
    unit: Unit
    whole_units_only: bool
    selling_price_paise: int | None
    cost_price_paise: int | None
    track_stock: bool
    low_stock_threshold_milli: int | None
    is_active: bool
    aliases: list[ProductAliasOut]
    created_at: datetime
    updated_at: datetime


class ProductWithStock(ProductOut):
    # None when the product does not track stock.
    stock_milli: int | None
    stock_status: StockStatus
