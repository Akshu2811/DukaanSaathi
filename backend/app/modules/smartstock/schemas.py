"""Response models for SmartStock. Quantities are integer thousandths of the product's unit."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field


class SalesOut(BaseModel):
    window_start: date = Field(description="First business day of the lookback window (today − 29).")
    window_end: date = Field(description="Today, in the business timezone.")
    first_stock_date: date | None = Field(description="Business date of the product's first stock movement.")
    days_observed: int = Field(description="Days from max(window_start, first_stock_date) to today, inclusive.")
    units_sold_milli: int = Field(description="Confirmed, un-reversed sale movements in those days.")
    average_daily_sales_milli: int | None = Field(
        description="units_sold / days_observed, rounded half up; null when history is insufficient."
    )
    history: Literal["sufficient", "insufficient_history", "no_stock_history"]


class StockoutOut(BaseModel):
    state: Literal["estimated", "out_of_stock", "no_recent_sales", "insufficient_history"]
    days_remaining: int | None = Field(description="floor(stock × days_observed / units_sold); 0 when out.")
    estimated_date: date | None
    is_estimate: bool = Field(description="Always true: based on past sales only, never a guarantee.")
    explanation: str


class ReorderOut(BaseModel):
    state: Literal["recommended", "at_threshold", "not_needed", "no_threshold"]
    quantity_milli: int | None = Field(description="threshold − stock when below; null without a threshold.")
    explanation: str


class ProductIntelOut(BaseModel):
    product_id: int
    code: str
    name: str
    unit: str
    stock_milli: int = Field(description="Sum of the product's stock movements (the one stock figure).")
    low_stock_threshold_milli: int | None
    stock_status: Literal["out_of_stock", "low_stock", "above_threshold", "no_threshold"]
    sales: SalesOut
    stockout: StockoutOut
    reorder: ReorderOut


class SummaryOut(BaseModel):
    tracked_products: int
    low_stock: int = Field(description="At or below the threshold but not out of stock.")
    out_of_stock: int
    no_threshold: int = Field(description="In stock, with no low-stock threshold set.")
    with_stockout_estimate: int
    reorder_recommended: int


class OverviewOut(BaseModel):
    as_of: date
    timezone: str
    lookback_days: int
    min_history_days: int
    summary: SummaryOut
    empty_state: Literal["no_products", "no_sales_history"] | None
    products: list[ProductIntelOut]
    notes: list[str]
