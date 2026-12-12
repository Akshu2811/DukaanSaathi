"""Response models for Business Brain. Money is integer paise; quantities integer thousandths."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from app.modules.customers.schemas import CustomerBrief


class PeriodOut(BaseModel):
    kind: Literal["day", "week", "range"]
    date_from: date = Field(serialization_alias="from")
    date_to: date = Field(serialization_alias="to")
    days: int
    timezone: str


class DaySalesOut(BaseModel):
    date: date
    net_sales_paise: int
    sale_count: int


class SalesOut(BaseModel):
    gross_sales_paise: int
    reversed_sales_paise: int
    net_sales_paise: int
    net_cash_sales_paise: int
    net_upi_sales_paise: int = Field(description="Declared by the shopkeeper, not verified.")
    net_credit_given_paise: int = Field(description="Udhaar given: not money collected.")
    sale_count: int
    reversal_count: int
    net_repayments_paise: int
    per_day: list[DaySalesOut]
    source: str
    basis: str


class MoneyOut(BaseModel):
    cash_collected_paise: int
    upi_collected_paise: int
    total_collected_paise: int
    credit_given_paise: int
    cash_expenses_paise: int
    upi_expenses_paise: int
    total_expenses_paise: int
    expense_count: int
    expenses_by_category: dict[str, int]
    cash_paid_to_suppliers_paise: int
    upi_paid_to_suppliers_paise: int
    total_paid_to_suppliers_paise: int
    purchases_total_paise: int = Field(description="Value of goods bought. Not the cost of goods sold.")
    purchase_count: int
    net_cash_movement_paise: int = Field(description="Recorded movement, not cash in hand.")
    net_upi_movement_paise: int
    net_total_movement_paise: int
    source: str
    basis: str


class BestSellerOut(BaseModel):
    rank: int
    tied: bool
    product_id: int
    code: str
    name: str
    unit: str
    quantity_milli: int
    sales_paise: int
    sale_count: int


class BestSellersOut(BaseModel):
    ranked_by: Literal["sales_value"]
    items: list[BestSellerOut]
    total_products: int
    sales_with_product_lines: int
    sales_without_product_lines: int
    source: str
    basis: str


class BestSellersReportOut(BestSellersOut):
    period: PeriodOut


class OwedOut(BaseModel):
    customer: CustomerBrief
    balance_paise: int


class OutstandingOut(BaseModel):
    total_paise: int
    customers_with_outstanding: int
    top: list[OwedOut]
    source: str
    basis: str


class ProfitReasonOut(BaseModel):
    code: Literal["no_costing_method", "no_sales", "sales_without_product_lines", "stock_without_recorded_cost"]
    count: int | None
    message: str


class ProfitOut(BaseModel):
    available: bool = Field(description="False until the cost of the goods sold is recorded reliably.")
    profit_paise: int | None
    reasons: list[ProfitReasonOut]
    basis: str


class SummaryOut(BaseModel):
    period: PeriodOut
    sales: SalesOut
    money: MoneyOut
    best_sellers: BestSellersOut
    outstanding: OutstandingOut
    profit: ProfitOut
    notes: list[str]
