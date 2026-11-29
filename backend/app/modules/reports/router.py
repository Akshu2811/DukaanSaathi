from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, Field

from app.core.clock import Now
from app.core.db import DbSession
from app.modules.customers.schemas import CustomerBrief
from app.modules.customers.service import customers_with_outstanding
from app.modules.reports import service
from app.modules.shops.deps import ShopId

router = APIRouter(tags=["reports"])


class DailySummaryOut(BaseModel):
    """One business day. Gross figures, reversals and net figures are separate categories."""

    date: date
    timezone: str
    total_sales_paise: int = Field(description="Gross sales recorded that day.")
    cash_sales_paise: int = Field(description="Cash part of the day's gross sales.")
    upi_sales_paise: int = Field(description="UPI part of the day's gross sales (declared, not verified).")
    credit_given_paise: int = Field(description="Credit (udhaar) part of the day's gross sales.")
    sale_count: int
    repayments_paise: int = Field(description="Gross customer repayments recorded that day.")
    cash_repayments_paise: int = Field(description="Gross repayments received in cash.")
    upi_repayments_paise: int = Field(description="Gross repayments received by UPI (declared, not verified).")
    repayment_count: int
    reversal_count: int
    reversed_sales_paise: int = Field(description="Sales undone by reversals recorded that day.")
    reversed_cash_sales_paise: int
    reversed_upi_sales_paise: int
    reversed_credit_paise: int
    reversed_repayments_paise: int = Field(description="Repayments undone by reversals recorded that day.")
    reversed_cash_repayments_paise: int
    reversed_upi_repayments_paise: int
    net_sales_paise: int = Field(description="total_sales_paise − reversed_sales_paise.")
    net_cash_sales_paise: int
    net_upi_sales_paise: int
    net_credit_given_paise: int
    net_repayments_paise: int
    net_cash_repayments_paise: int
    net_upi_repayments_paise: int
    cash_collected_paise: int = Field(
        description="Net cash sales plus net cash repayments. Cash only. This is not cash in hand."
    )
    upi_collected_paise: int = Field(
        description="Net UPI sales plus net UPI repayments, as declared by the shopkeeper (not verified)."
    )
    total_collected_paise: int = Field(
        description="cash_collected_paise + upi_collected_paise. Credit (udhaar) is not collected money."
    )
    outstanding_end_of_day_paise: int = Field(description="Total customer credit owed at the end of the day.")
    current_outstanding_paise: int = Field(description="Total customer credit owed right now.")
    customers_with_outstanding: int = Field(description="Customers who owe money right now.")


class OutstandingCustomerOut(BaseModel):
    customer: CustomerBrief
    balance_paise: int


@router.get("/reports/daily", response_model=DailySummaryOut)
def daily_report(
    request: Request,
    db: DbSession,
    shop_id: ShopId,
    now: Now,
    day: Annotated[date | None, Query(alias="date")] = None,
) -> DailySummaryOut:
    timezone = request.app.state.settings.business_timezone
    summary = service.daily_summary(
        db, shop_id, day or service.business_date(now, timezone), timezone
    )
    return DailySummaryOut(**summary.__dict__)


@router.get("/reports/outstanding", response_model=list[OutstandingCustomerOut])
def outstanding_customers(
    db: DbSession, shop_id: ShopId, limit: Annotated[int, Query(ge=1, le=100)] = 10
) -> list[OutstandingCustomerOut]:
    return [
        OutstandingCustomerOut(customer=CustomerBrief.model_validate(c), balance_paise=balance)
        for c, balance in customers_with_outstanding(db, shop_id, limit=limit)
    ]
