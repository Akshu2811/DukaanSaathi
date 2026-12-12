"""Business Brain: read-only, explainable business insights (Day 2, Phase 3).

Every figure comes from an existing authoritative calculation; nothing is stored or written:
- Sales: `reports.service.daily_summary` for each business day of the period (net = gross −
  reversals recorded that day, exactly the daily report). A week is the sum of its days.
- Money in / out: `reports.finances.finances` for the period (collected, expenses, supplier
  payments at purchase time, recorded net movement; never "cash in hand").
- Customer outstanding: the customer ledger balances (`reports.service._outstanding`,
  `customers.service.customers_with_outstanding`), right now.
- Best sellers: `sale_lines` of confirmed ledger sales recorded in the period whose sale has not
  been reversed (a ledger reversal row points at it), ranked by sales value.
- Profit: not calculated. The cost of the goods sold is not recorded (no approved costing method;
  sales without product lines; stock without a recorded cost). Purchases are stock bought, never
  the cost of goods sold. The response says exactly what is missing.

Periods (business timezone): "day" = one business date; "week" = Monday to Sunday of that date,
ending today at the latest. Dates after today are refused.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from sqlalchemy import distinct, func, select
from sqlalchemy.orm import Session

from app.core.errors import DomainError
from app.modules.customers.schemas import CustomerBrief
from app.modules.customers.service import customers_with_outstanding
from app.modules.inventory.models import StockMovement
from app.modules.ledger.models import LedgerTransaction, TransactionKind
from app.modules.products.models import Product
from app.modules.purchases.models import PurchaseLine
from app.modules.reports.finances import MAX_DAYS, finances
from app.modules.reports.service import _outstanding, business_day_bounds, daily_summary
from app.modules.sales.models import SaleLine

SUMMARY_BEST_LIMIT = 5
OUTSTANDING_LIMIT = 5
_T = LedgerTransaction
NOTES = [
    "Read-only: Business Brain never records a sale, payment, expense, purchase or stock movement.",
    "Only confirmed records count; previews and cancelled entries are never included.",
    "Sales figures are the daily report's: a reversal counts on the day it is recorded.",
    "Money figures are recorded movements, not cash in hand. UPI is as declared, not verified.",
    "Best sellers count only confirmed sales with product lines that were not reversed.",
    "Profit is not calculated until the cost of the goods sold is recorded reliably.",
]


@dataclass(frozen=True)
class Period:
    kind: str  # "day" | "week" | "range"
    start: date
    end: date
    timezone: str

    def out(self) -> dict[str, Any]:
        return {"kind": self.kind, "from": self.start.isoformat(), "to": self.end.isoformat(),
                "days": (self.end - self.start).days + 1, "timezone": self.timezone}


def _not_future(day: date, today: date) -> None:
    if day > today:
        raise DomainError(
            "BRAIN_DATE_IN_FUTURE", "Business Brain answers only for dates up to today.",
            details={"date": day.isoformat(), "today": today.isoformat()},
        )  # fmt: skip


def period_for(kind: str, day: date, today: date, timezone: str) -> Period:
    _not_future(day, today)
    if kind == "day":
        return Period("day", day, day, timezone)
    monday = day - timedelta(days=day.weekday())
    return Period("week", monday, min(monday + timedelta(days=6), today), timezone)


def range_period(start: date, end: date, today: date, timezone: str) -> Period:
    if start > end:
        raise DomainError(
            "REPORT_RANGE_INVALID", "The start date must not be after the end date.",
            details={"from": start.isoformat(), "to": end.isoformat()},
        )  # fmt: skip
    if (end - start).days + 1 > MAX_DAYS:
        raise DomainError("REPORT_RANGE_TOO_LONG", f"A report can cover at most {MAX_DAYS} days.")
    _not_future(end, today)
    return Period("range", start, end, timezone)


# --- Sections -----------------------------------------------------------------------------------

def sales_section(db: Session, shop_id: int, p: Period) -> dict[str, Any]:
    keys = ("total_sales_paise", "reversed_sales_paise", "net_sales_paise", "net_cash_sales_paise",
            "net_upi_sales_paise", "net_credit_given_paise", "sale_count", "reversal_count", "net_repayments_paise")
    totals = dict.fromkeys(keys, 0)
    per_day = []
    day = p.start
    while day <= p.end:
        s = daily_summary(db, shop_id, day, p.timezone)
        for key in keys:
            totals[key] += getattr(s, key)
        per_day.append({"date": day.isoformat(), "net_sales_paise": s.net_sales_paise, "sale_count": s.sale_count})
        day += timedelta(days=1)
    gross = totals.pop("total_sales_paise")
    return {
        "gross_sales_paise": gross, **totals, "per_day": per_day,
        "source": "reports.daily_summary for each business day",
        "basis": "Net sales = sales recorded − reversals recorded in the period (same as the daily report); "
                 "cash, UPI and udhaar parts are shown separately; udhaar is not money collected.",
    }


def money_section(db: Session, shop_id: int, p: Period) -> dict[str, Any]:
    f = finances(db, shop_id, p.start, p.end, p.timezone)
    keys = ("cash_collected_paise", "upi_collected_paise", "total_collected_paise", "credit_given_paise",
            "cash_expenses_paise", "upi_expenses_paise", "total_expenses_paise", "expense_count",
            "cash_paid_to_suppliers_paise", "upi_paid_to_suppliers_paise", "total_paid_to_suppliers_paise",
            "purchases_total_paise", "purchase_count", "net_cash_movement_paise", "net_upi_movement_paise",
            "net_total_movement_paise")
    return {
        **{k: getattr(f, k) for k in keys}, "expenses_by_category": dict(f.expenses_by_category),
        "source": "reports.finances (GET /api/reports/finances)",
        "basis": "Recorded net movement = collected − expenses − paid to suppliers at purchase time. It is a recorded "
                 "movement, not cash in hand; opening cash and unrecorded money are unknown.",
    }


def outstanding_section(db: Session, shop_id: int, limit: int = OUTSTANDING_LIMIT) -> dict[str, Any]:
    total, debtors = _outstanding(db, shop_id, None)
    top = [
        {"customer": CustomerBrief.model_validate(c).model_dump(mode="json"), "balance_paise": balance}
        for c, balance in customers_with_outstanding(db, shop_id, limit=limit)
    ]
    return {
        "total_paise": total, "customers_with_outstanding": debtors, "top": top,
        "source": "customer ledger balances (GET /api/reports/outstanding)",
        "basis": "Each customer's balance is the sum of their ledger rows right now (sales on udhaar − repayments, "
                 "reversals included); advances are not counted as money owed.",
    }


def _period_sales(db: Session, shop_id: int, p: Period):  # type: ignore[no-untyped-def]
    start, _ = business_day_bounds(p.start, p.timezone)
    _, end = business_day_bounds(p.end, p.timezone)
    reversed_ids = select(_T.reverses_id).where(
        _T.shop_id == shop_id, _T.kind == TransactionKind.REVERSAL, _T.reverses_id.is_not(None)
    )
    return select(_T.id).where(
        _T.shop_id == shop_id, _T.kind == TransactionKind.SALE, _T.occurred_at >= start, _T.occurred_at < end,
        _T.id.not_in(reversed_ids),
    )


def best_sellers(db: Session, shop_id: int, p: Period, limit: int) -> dict[str, Any]:
    sales = _period_sales(db, shop_id, p)
    sale_count = int(db.scalar(select(func.count()).select_from(sales.subquery())) or 0)
    with_lines = int(db.scalar(
        select(func.count(distinct(SaleLine.transaction_id))).where(
            SaleLine.shop_id == shop_id, SaleLine.transaction_id.in_(sales))
    ) or 0)
    rows = db.execute(
        select(Product, func.sum(SaleLine.quantity_milli), func.sum(SaleLine.line_total_paise),
               func.count(distinct(SaleLine.transaction_id)))
        .join(Product, Product.id == SaleLine.product_id)
        .where(SaleLine.shop_id == shop_id, Product.shop_id == shop_id, SaleLine.transaction_id.in_(sales))
        .group_by(Product.id)
    ).all()
    ordered = sorted(rows, key=lambda r: (-int(r[2]), r[0].name.lower(), r[0].id))
    values = [int(r[2]) for r in ordered]
    items = []
    for i, (product, qty, value, count) in enumerate(ordered):
        items.append({
            "rank": values.index(int(value)) + 1, "tied": values.count(int(value)) > 1,
            "product_id": product.id, "code": product.code, "name": product.name, "unit": product.unit,
            "quantity_milli": int(qty), "sales_paise": int(value), "sale_count": int(count),
        })
    return {
        "ranked_by": "sales_value", "items": items[:limit], "total_products": len(items),
        "sales_with_product_lines": with_lines, "sales_without_product_lines": sale_count - with_lines,
        "source": "sale_lines of confirmed, un-reversed ledger sales recorded in the period",
        "basis": "Ranked by the value of each product's sale lines (quantities in different units are not "
                 "comparable); equal values share a rank. Sales recorded without product lines cannot be "
                 "attributed to a product and are only counted.",
    }


def profit_section(db: Session, shop_id: int, p: Period, best: dict[str, Any]) -> dict[str, Any]:
    reasons: list[dict[str, Any]] = [{
        "code": "no_costing_method", "count": None,
        "message": "No cost-of-goods method (for example FIFO or average cost) has been approved, so the cost "
                   "of the goods sold is not known.",
    }]
    sold = best["sales_with_product_lines"] + best["sales_without_product_lines"]
    if sold == 0:
        reasons.append({"code": "no_sales", "count": 0, "message": "No confirmed sales in this period."})
    if best["sales_without_product_lines"]:
        reasons.append({
            "code": "sales_without_product_lines", "count": best["sales_without_product_lines"],
            "message": "Some sales were recorded without products, so what was sold (and its cost) is unknown.",
        })
    sold_ids = list(db.scalars(
        select(SaleLine.product_id).distinct().where(
            SaleLine.shop_id == shop_id, SaleLine.transaction_id.in_(_period_sales(db, shop_id, p)))
    ))
    if sold_ids:
        uncosted = select(StockMovement.product_id).where(
            StockMovement.shop_id == shop_id, StockMovement.kind.in_(("opening", "adjustment")))
        purchased = select(PurchaseLine.product_id).where(PurchaseLine.shop_id == shop_id)
        missing = int(db.scalar(
            select(func.count()).select_from(Product).where(
                Product.shop_id == shop_id, Product.id.in_(sold_ids),
                Product.id.in_(uncosted) | Product.id.not_in(purchased))
        ) or 0)
        if missing:
            reasons.append({
                "code": "stock_without_recorded_cost", "count": missing,
                "message": "Some products sold have stock without a recorded cost (opening stock, adjustments, "
                           "or never bought through a purchase).",
            })
    return {
        "available": False, "profit_paise": None, "reasons": reasons,
        "basis": "Profit = sales − cost of the goods sold − expenses. The cost of the goods sold is not recorded "
                 "reliably, so profit is not calculated. Purchases are stock bought, not the cost of goods sold, "
                 "and are never used in its place.",
    }


def summary(db: Session, shop_id: int, p: Period) -> dict[str, Any]:
    best = best_sellers(db, shop_id, p, SUMMARY_BEST_LIMIT)
    return {
        "period": p.out(),
        "sales": sales_section(db, shop_id, p),
        "money": money_section(db, shop_id, p),
        "best_sellers": best,
        "outstanding": outstanding_section(db, shop_id),
        "profit": profit_section(db, shop_id, p, best),
        "notes": NOTES,
    }
