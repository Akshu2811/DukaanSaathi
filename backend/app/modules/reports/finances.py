"""Shop finances over a date range (Round 3 Module 3): money recorded coming in, money recorded
going out, and balances owed both ways. Read-only. The Round 2 daily summary is unchanged.

Every table here is append-only with reversal rows that store negated amounts, so a plain SUM
over a period is already net of the corrections in it.

Which day a row counts on:
- Ledger rows (sales, repayments and their reversals) count on the business day they were
  recorded (`occurred_at`), exactly like the daily summary. A ledger reversal counts on the day
  it is recorded.
- Expenses and purchases count on their own date (`spent_on`, `purchased_on`), which the
  shopkeeper may set in the past. Their reversals copy that date, so a correction changes the
  day the expense or purchase happened.

Wording rules (CLAUDE.md): "collected", never "cash in hand"; cash and UPI separately; credit is
never money collected; UPI is declared, never verified. The net figures are recorded movements
only: opening cash, withdrawals and anything not recorded are unknown, so they are not a cash
balance. There is no profit figure: purchases are stock bought, not the cost of goods sold.
"""

from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.core.errors import DomainError
from app.modules.expenses.models import CATEGORIES, Expense
from app.modules.ledger.models import LedgerTransaction, PaymentMethod, TransactionKind
from app.modules.purchases.models import Purchase
from app.modules.reports.service import _outstanding, business_day_bounds

MAX_DAYS = 366
_T, _E, _P = LedgerTransaction, Expense, Purchase


@dataclass(frozen=True)
class Finances:
    date_from: date
    date_to: date
    timezone: str
    # Money in (net of reversals), from the ledger
    cash_collected_paise: int
    upi_collected_paise: int
    total_collected_paise: int
    credit_given_paise: int  # net udhaar given: not money collected
    # Money out: expenses (net of reversals)
    cash_expenses_paise: int
    upi_expenses_paise: int
    total_expenses_paise: int
    expense_count: int
    expenses_by_category: dict[str, int] = field(default_factory=dict)
    # Money out: paid to suppliers at purchase time (net of reversals)
    cash_paid_to_suppliers_paise: int = 0
    upi_paid_to_suppliers_paise: int = 0
    total_paid_to_suppliers_paise: int = 0
    purchases_total_paise: int = 0  # value of goods bought (paid or not)
    purchases_unpaid_paise: int = 0  # part of those purchases left unpaid
    purchase_count: int = 0
    # Recorded movement = collected - expenses - paid to suppliers (not a cash balance)
    net_cash_movement_paise: int = 0
    net_upi_movement_paise: int = 0
    net_total_movement_paise: int = 0
    # Balances right now
    customers_owe_paise: int = 0
    customers_with_outstanding: int = 0
    owed_to_suppliers_paise: int = 0


def _sum(expr, where):  # type: ignore[no-untyped-def]
    return func.coalesce(func.sum(case((where, expr), else_=0)), 0)


def finances(db: Session, shop_id: int, date_from: date, date_to: date, timezone: str) -> Finances:
    if date_from > date_to:
        raise DomainError(
            "REPORT_RANGE_INVALID", "The start date must not be after the end date.",
            details={"from": date_from.isoformat(), "to": date_to.isoformat()},
        )  # fmt: skip
    if (date_to - date_from).days + 1 > MAX_DAYS:
        raise DomainError("REPORT_RANGE_TOO_LONG", f"A report can cover at most {MAX_DAYS} days.")
    start, _ = business_day_bounds(date_from, timezone)
    _, end = business_day_bounds(date_to, timezone)

    sale_or_rev = _T.kind.in_((TransactionKind.SALE, TransactionKind.REVERSAL))
    repay_or_rev = _T.kind.in_((TransactionKind.REPAYMENT, TransactionKind.REVERSAL))
    cash_sales, upi_sales, credit, cash_repay, upi_repay = (
        int(v)
        for v in db.execute(
            select(
                _sum(_T.cash_paise, sale_or_rev),
                _sum(_T.upi_paise, sale_or_rev),
                _sum(_T.credit_paise, sale_or_rev),
                _sum(_T.repayment_paise, repay_or_rev & (_T.repayment_method == PaymentMethod.CASH)),
                _sum(_T.repayment_paise, repay_or_rev & (_T.repayment_method == PaymentMethod.UPI)),
            ).where(_T.shop_id == shop_id, _T.occurred_at >= start, _T.occurred_at < end)
        ).one()
    )
    cash_in, upi_in = cash_sales + cash_repay, upi_sales + upi_repay

    in_period_e = (_E.shop_id == shop_id) & (_E.spent_on >= date_from) & (_E.spent_on <= date_to)
    cash_exp, upi_exp, exp_count = (
        int(v)
        for v in db.execute(
            select(
                _sum(_E.amount_paise, _E.paid_method == "cash"),
                _sum(_E.amount_paise, _E.paid_method == "upi"),
                func.coalesce(func.sum(case((_E.kind == "expense", 1), else_=-1)), 0),  # an expense and its reversal cancel
            ).where(in_period_e)
        ).one()
    )
    by_category = dict.fromkeys(CATEGORIES, 0)
    for category, amount in db.execute(
        select(_E.category, func.sum(_E.amount_paise)).where(in_period_e).group_by(_E.category)
    ):
        by_category[category] = int(amount)

    in_period_p = (_P.shop_id == shop_id) & (_P.purchased_on >= date_from) & (_P.purchased_on <= date_to)
    cash_paid, upi_paid, bought, paid, p_count = (
        int(v)
        for v in db.execute(
            select(
                _sum(_P.paid_paise, _P.paid_method == "cash"),
                _sum(_P.paid_paise, _P.paid_method == "upi"),
                func.coalesce(func.sum(_P.total_paise), 0),
                func.coalesce(func.sum(_P.paid_paise), 0),
                func.coalesce(func.sum(case((_P.kind == "purchase", 1), else_=-1)), 0),
            ).where(in_period_p)
        ).one()
    )
    owed_to_suppliers = int(
        db.scalar(select(func.coalesce(func.sum(_P.total_paise - _P.paid_paise), 0)).where(_P.shop_id == shop_id))
    )
    customers_owe, debtors = _outstanding(db, shop_id, None)

    net_cash = cash_in - cash_exp - cash_paid
    net_upi = upi_in - upi_exp - upi_paid
    return Finances(
        date_from=date_from,
        date_to=date_to,
        timezone=timezone,
        cash_collected_paise=cash_in,
        upi_collected_paise=upi_in,
        total_collected_paise=cash_in + upi_in,
        credit_given_paise=credit,
        cash_expenses_paise=cash_exp,
        upi_expenses_paise=upi_exp,
        total_expenses_paise=cash_exp + upi_exp,
        expense_count=exp_count,
        expenses_by_category=by_category,
        cash_paid_to_suppliers_paise=cash_paid,
        upi_paid_to_suppliers_paise=upi_paid,
        total_paid_to_suppliers_paise=cash_paid + upi_paid,
        purchases_total_paise=bought,
        purchases_unpaid_paise=bought - paid,
        purchase_count=p_count,
        net_cash_movement_paise=net_cash,
        net_upi_movement_paise=net_upi,
        net_total_movement_paise=net_cash + net_upi,
        customers_owe_paise=customers_owe,
        customers_with_outstanding=debtors,
        owed_to_suppliers_paise=owed_to_suppliers,
    )
