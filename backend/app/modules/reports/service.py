"""Daily summary over the append-only ledger.

Day boundaries are midnight to midnight in the business timezone (Asia/Kolkata by default).

The figures are kept in separate categories, so reversals never look like unexplained
negative sales:
- Sales (gross): every sale recorded that day, split into its cash and credit parts.
- Repayments (gross): every customer repayment recorded that day.
- Reversals: corrections recorded that day, shown as positive amounts by what they undid
  (sales, the cash and credit parts of those sales, and repayments). A reversal counts on
  the day it is recorded; earlier days are never rewritten.
- Net figures = gross − reversals recorded that day.

cash_collected_paise is the net cash part of sales plus net repayments. It is NOT cash in
hand: expenses, withdrawals and other cash movements aren't tracked.
"""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.modules.ledger.models import LedgerTransaction, TransactionKind

_T = LedgerTransaction


@dataclass(frozen=True)
class DailySummary:
    date: date
    timezone: str
    # Gross sales recorded that day
    total_sales_paise: int
    cash_sales_paise: int
    credit_given_paise: int
    sale_count: int
    # Gross customer repayments recorded that day
    repayments_paise: int
    repayment_count: int
    # Reversals recorded that day (positive amounts of what was undone)
    reversal_count: int
    reversed_sales_paise: int
    reversed_cash_sales_paise: int
    reversed_credit_paise: int
    reversed_repayments_paise: int
    # Net = gross - reversals
    net_sales_paise: int
    net_cash_sales_paise: int
    net_credit_given_paise: int
    net_repayments_paise: int
    cash_collected_paise: int
    # Balances
    outstanding_end_of_day_paise: int
    current_outstanding_paise: int
    customers_with_outstanding: int


def business_day_bounds(day: date, timezone: str) -> tuple[datetime, datetime]:
    tz = ZoneInfo(timezone)
    start = datetime.combine(day, time.min, tzinfo=tz)
    end = datetime.combine(day + timedelta(days=1), time.min, tzinfo=tz)
    return start, end


def business_date(now: datetime, timezone: str) -> date:
    return now.astimezone(ZoneInfo(timezone)).date()


def _sum_where(column, kind: TransactionKind):  # type: ignore[no-untyped-def]
    return func.coalesce(func.sum(case((_T.kind == kind, column), else_=0)), 0)


def _count(kind: TransactionKind):  # type: ignore[no-untyped-def]
    return func.coalesce(func.sum(case((_T.kind == kind, 1), else_=0)), 0)


def _outstanding(db: Session, shop_id: int, before: datetime | None) -> tuple[int, int]:
    """(total owed, number of customers owing), counting transactions before `before`."""
    per_customer = select(func.sum(_T.balance_delta_paise).label("balance")).where(
        _T.shop_id == shop_id, _T.customer_id.is_not(None)
    )
    if before is not None:
        per_customer = per_customer.where(_T.occurred_at < before)
    sub = per_customer.group_by(_T.customer_id).subquery()
    total, debtors = db.execute(
        select(func.coalesce(func.sum(sub.c.balance), 0), func.count()).where(sub.c.balance > 0)
    ).one()
    return int(total), int(debtors)


def daily_summary(db: Session, shop_id: int, day: date, timezone: str) -> DailySummary:
    start, end = business_day_bounds(day, timezone)
    row = db.execute(
        select(
            _sum_where(_T.total_paise, TransactionKind.SALE),
            _sum_where(_T.cash_paise, TransactionKind.SALE),
            _sum_where(_T.credit_paise, TransactionKind.SALE),
            _count(TransactionKind.SALE),
            _sum_where(_T.repayment_paise, TransactionKind.REPAYMENT),
            _count(TransactionKind.REPAYMENT),
            _count(TransactionKind.REVERSAL),
            # Reversal rows store negated amounts; negate again to report what was undone.
            -_sum_where(_T.total_paise, TransactionKind.REVERSAL),
            -_sum_where(_T.cash_paise, TransactionKind.REVERSAL),
            -_sum_where(_T.credit_paise, TransactionKind.REVERSAL),
            -_sum_where(_T.repayment_paise, TransactionKind.REVERSAL),
        ).where(_T.shop_id == shop_id, _T.occurred_at >= start, _T.occurred_at < end)
    ).one()
    (
        sales,
        cash_sales,
        credit,
        sale_count,
        repayments,
        repayment_count,
        reversal_count,
        rev_sales,
        rev_cash,
        rev_credit,
        rev_repayments,
    ) = (int(v) for v in row)

    outstanding_eod, _ = _outstanding(db, shop_id, end)
    current, debtors = _outstanding(db, shop_id, None)
    net_cash_sales = cash_sales - rev_cash
    net_repayments = repayments - rev_repayments

    return DailySummary(
        date=day,
        timezone=timezone,
        total_sales_paise=sales,
        cash_sales_paise=cash_sales,
        credit_given_paise=credit,
        sale_count=sale_count,
        repayments_paise=repayments,
        repayment_count=repayment_count,
        reversal_count=reversal_count,
        reversed_sales_paise=rev_sales,
        reversed_cash_sales_paise=rev_cash,
        reversed_credit_paise=rev_credit,
        reversed_repayments_paise=rev_repayments,
        net_sales_paise=sales - rev_sales,
        net_cash_sales_paise=net_cash_sales,
        net_credit_given_paise=credit - rev_credit,
        net_repayments_paise=net_repayments,
        cash_collected_paise=net_cash_sales + net_repayments,
        outstanding_end_of_day_paise=outstanding_eod,
        current_outstanding_paise=current,
        customers_with_outstanding=debtors,
    )
