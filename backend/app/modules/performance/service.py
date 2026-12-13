"""Monthly Profit & Loss: deterministic, read-only, scoped to one shop.

    Gross profit = net sales − cost of the products sold
    Net profit   = gross profit − other shop expenses

Sources (all append-only tables with negated reversal rows; nothing is written here):
- Net sales: ledger `sale` rows recorded in the month plus the reversal rows of sales recorded in
  the month (a reversal counts in the month it is recorded, exactly like the daily report, so a
  month's net sales equals the sum of its daily reports). The udhaar part is still a sale; it is
  shown separately because it is not money collected. Repayments are never sales.
- Discounts: there is no separate discount record. A sale's lines must add up to its total, so a
  discount is already inside the line totals and the sale total.
- Cost of products sold: the weighted average cost of the stock on hand when the sale was recorded
  (see `CostBook`): purchases at what was paid for them, opening stock at the product's cost
  price. A reversed sale takes back exactly the cost its sale had, in the month of the reversal.
- Other shop expenses: `expenses` rows (and their reversals) with `spent_on` in the month, each
  once. Purchases are stock bought, never an expense, and are never the cost of products sold.

When the cost of some sales is unknown (a sale recorded without products, or a product with no
purchase and no cost price), profit is NOT shown: `profit_known` is false and the response says how
much of the month's sales has no known cost. The month's figures are never estimated.

Months use the business timezone. The current month is marked `is_current` (it is not over); its
comparison is with the same days of the previous month.
"""

from bisect import bisect_right
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from itertools import accumulate
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import DomainError
from app.modules.expenses.models import CATEGORIES, Expense
from app.modules.inventory.models import StockMovement
from app.modules.ledger.models import LedgerTransaction, TransactionKind
from app.modules.products.models import Product
from app.modules.purchases.models import Purchase, PurchaseLine
from app.modules.reports.service import business_date, business_day_bounds
from app.modules.sales.models import SaleLine

_T = LedgerTransaction
MAX_HISTORY = 11
DEFAULT_HISTORY = 5
# A change in the product cost share smaller than ₹1 in every ₹100 of sales is not called a reason.
SHARE_THRESHOLD = 100  # paise per ₹100 of sales


def _round_div(numerator: int, denominator: int) -> int:
    """Integer division rounded half away from zero (no floats)."""
    sign = -1 if (numerator < 0) != (denominator < 0) else 1
    n, d = abs(numerator), abs(denominator)
    return sign * ((2 * n + d) // (2 * d))


# --- Months ---------------------------------------------------------------------------------------

def parse_month(text: str) -> tuple[int, int]:
    year, month = (int(x) for x in text.split("-"))
    return year, month


def month_start(year: int, month: int) -> date:
    return date(year, month, 1)


def add_months(day: date, delta: int) -> date:
    """The first day of the month `delta` months after the month of `day`."""
    index = day.year * 12 + (day.month - 1) + delta
    return date(index // 12, index % 12 + 1, 1)


def month_end(first: date) -> date:
    return add_months(first, 1) - timedelta(days=1)


# --- Cost of products sold ------------------------------------------------------------------------

@dataclass
class _CostHistory:
    """Per product: purchase dates with running quantity and value totals."""

    dates: list[date] = field(default_factory=list)
    qty: list[int] = field(default_factory=list)  # cumulative quantity_milli
    value: list[int] = field(default_factory=list)  # cumulative line_total_paise


@dataclass
class _Pool:
    """One stock-tracked product's stock on hand: quantity and value (both integers)."""

    qty: int = 0
    value: int = 0
    known: bool = True  # False while the shelf holds stock whose cost was never recorded

    def add(self, qty: int, cost: int | None) -> None:
        if cost is None:
            self.known = False
            cost = 0
        self.qty += qty
        self.value += cost

    def take(self, qty: int) -> int | None:
        """Remove `qty` at the running average; the cost taken, or None when it is unknown."""
        cost = _round_div(self.value * qty, self.qty) if self.qty > 0 else 0
        known = self.known and self.qty > 0
        self.qty -= qty
        self.value -= cost
        if self.qty <= 0:  # an empty shelf starts again with a clean average
            self.qty, self.value, self.known = 0, 0, True
        return cost if known else None

    def remove(self, qty: int, cost: int) -> None:
        """Take out `qty` at a known cost (a reversed purchase takes back what it added)."""
        self.qty -= qty
        self.value -= cost
        if self.qty <= 0:
            self.qty, self.value, self.known = 0, 0, True

    def average_of(self, qty: int) -> int | None:
        if self.qty > 0 and self.known:
            return _round_div(self.value * qty, self.qty)
        return None


class CostBook:
    """The cost of every sale line, worked out once for the shop.

    Stock-tracked products: a running weighted average over the stock on hand, replayed from the
    append-only stock movements in the order they were recorded. A purchase adds its line total;
    opening stock adds the product's cost price (unknown without one); an adjustment adds or takes
    at the running average; a sale takes at the running average (that is its cost); a reversed sale
    puts back exactly the cost it took; a reversed purchase takes back its line total.
    Products that do not track stock have no movements: their sale lines cost the average price of
    the product's un-reversed purchases dated up to the day of the sale, else the cost price.
    """

    def __init__(self, db: Session, shop_id: int) -> None:
        self.products = {p.id: p for p in db.scalars(select(Product).where(Product.shop_id == shop_id))}
        lines = db.execute(
            select(PurchaseLine.movement_id, PurchaseLine.product_id, Purchase.purchased_on, PurchaseLine.quantity_milli,
                   PurchaseLine.line_total_paise, Purchase.id)
            .join(Purchase, Purchase.id == PurchaseLine.purchase_id)
            .where(PurchaseLine.shop_id == shop_id, Purchase.shop_id == shop_id)
            .order_by(PurchaseLine.product_id, Purchase.purchased_on, PurchaseLine.id)
        ).all()  # fmt: skip
        purchase_cost = {m: total for m, _, _, _, total, _ in lines if m is not None}
        reversed_purchases = set(db.scalars(
            select(Purchase.reverses_id).where(Purchase.shop_id == shop_id, Purchase.reverses_id.is_not(None))))

        # Untracked products: purchases by date.
        grouped: dict[int, list[tuple[date, int, int]]] = defaultdict(list)
        for movement_id, product_id, day, qty, value, purchase_id in lines:
            if movement_id is None and purchase_id not in reversed_purchases:
                grouped[product_id].append((day, qty, value))
        self.history: dict[int, _CostHistory] = {
            product_id: _CostHistory(
                dates=[d for d, _, _ in items],
                qty=list(accumulate(q for _, q, _ in items)),
                value=list(accumulate(v for _, _, v in items)),
            )
            for product_id, items in grouped.items()
        }

        # Tracked products: replay the movements.
        movements = db.scalars(
            select(StockMovement).where(StockMovement.shop_id == shop_id).order_by(StockMovement.id)
        ).all()
        by_id = {m.id: m for m in movements}
        pools: dict[int, _Pool] = defaultdict(_Pool)
        self.movement_cost: dict[int, int | None] = {}  # the cost each movement took or added
        for m in movements:
            pool = pools[m.product_id]
            qty = abs(m.quantity_delta_milli)
            if m.kind == "purchase":
                cost: int | None = purchase_cost.get(m.id)
                pool.add(qty, cost)
            elif m.kind == "opening":
                cost = self._cost_price(m.product_id, qty)
                pool.add(qty, cost)
            elif m.kind == "reversal" and m.reverses_id in by_id:
                original = by_id[m.reverses_id]
                undo = self.movement_cost.get(original.id)
                if m.quantity_delta_milli > 0:  # puts back what a sale or a removal took
                    cost = undo if original.kind == "sale" else pool.average_of(qty)
                    pool.add(qty, cost if cost is not None else self._cost_price(m.product_id, qty))
                else:  # takes back a purchase, an opening or an addition
                    cost = undo
                    if cost is None:
                        pool.take(qty)
                    else:
                        pool.remove(qty, cost)
            elif m.quantity_delta_milli > 0:  # an adjustment that adds stock
                cost = pool.average_of(qty)
                pool.add(qty, cost if cost is not None else self._cost_price(m.product_id, qty))
            else:  # a sale, or an adjustment that removes stock
                cost = pool.take(qty)
            self.movement_cost[m.id] = cost

    def _cost_price(self, product_id: int, quantity_milli: int) -> int | None:
        product = self.products.get(product_id)
        if product is not None and product.cost_price_paise is not None:
            return _round_div(quantity_milli * product.cost_price_paise, 1000)
        return None

    def cost(self, line: SaleLine, sold_on: date) -> int | None:
        """The cost of one sale line, or None when it is unknown."""
        if line.movement_id is not None:
            return self.movement_cost.get(line.movement_id)
        h = self.history.get(line.product_id)
        if h is not None:
            i = bisect_right(h.dates, sold_on) - 1
            if i >= 0:
                return _round_div(line.quantity_milli * h.value[i], h.qty[i])
        return self._cost_price(line.product_id, line.quantity_milli)


# --- One period -----------------------------------------------------------------------------------

@dataclass
class _ProductFigures:
    sales: int = 0
    cost: int = 0
    quantity_milli: int = 0


def period_figures(db: Session, shop_id: int, start: date, end: date, timezone: str, book: CostBook) -> dict[str, Any]:
    """Net sales, cost of products sold, expenses and profit for the business days [start, end]."""
    lo, _ = business_day_bounds(start, timezone)
    _, hi = business_day_bounds(end, timezone)
    rows = list(db.scalars(
        select(_T).where(_T.shop_id == shop_id, _T.occurred_at >= lo, _T.occurred_at < hi,
                         _T.kind.in_((TransactionKind.SALE, TransactionKind.REVERSAL)))
        .order_by(_T.occurred_at, _T.id)
    ))  # fmt: skip
    reversal_rows = [r for r in rows if r.kind == TransactionKind.REVERSAL]
    originals = {
        o.id: o for o in db.scalars(
            select(_T).where(_T.shop_id == shop_id, _T.id.in_([r.reverses_id for r in reversal_rows])))
    } if reversal_rows else {}
    sales = [r for r in rows if r.kind == TransactionKind.SALE]
    sale_reversals = [(r, originals[r.reverses_id]) for r in reversal_rows
                      if r.reverses_id in originals and originals[r.reverses_id].kind == TransactionKind.SALE]
    tx_ids = [s.id for s in sales] + [o.id for _, o in sale_reversals]
    lines_by_tx: dict[int, list[SaleLine]] = defaultdict(list)
    if tx_ids:
        for line in db.scalars(select(SaleLine).where(SaleLine.shop_id == shop_id, SaleLine.transaction_id.in_(tx_ids))
                               .order_by(SaleLine.id)):
            lines_by_tx[line.transaction_id].append(line)

    # A sale reversed inside the same period cancels out exactly; it never makes the cost unknown.
    in_period = {s.id for s in sales}
    cancelled = {o.id for _, o in sale_reversals if o.id in in_period}

    gross = reversed_total = credit = cogs = 0
    without_cost = 0  # value of sales whose cost is unknown (net)
    unknown_sales = unknown_lines = 0
    products_without_cost: set[int] = set()
    per_product: dict[int, _ProductFigures] = defaultdict(_ProductFigures)

    def take(tx: LedgerTransaction, sign: int, skip_coverage: bool) -> None:
        nonlocal cogs, without_cost, unknown_sales, unknown_lines
        sold_on = business_date(tx.occurred_at, timezone)
        lines = lines_by_tx.get(tx.id, [])
        if not lines:
            if not skip_coverage:
                without_cost += sign * tx.total_paise
                unknown_sales += 1
            return
        for line in lines:
            cost = book.cost(line, sold_on)
            figures = per_product[line.product_id]
            figures.sales += sign * line.line_total_paise
            figures.quantity_milli += sign * line.quantity_milli
            if cost is None:
                if not skip_coverage:
                    without_cost += sign * line.line_total_paise
                    unknown_lines += 1
                    products_without_cost.add(line.product_id)
                continue
            cogs += sign * cost
            figures.cost += sign * cost

    for s in sales:
        gross += s.total_paise
        credit += s.credit_paise
        take(s, 1, s.id in cancelled)
    for r, original in sale_reversals:
        reversed_total += -r.total_paise
        credit += r.credit_paise
        take(original, -1, original.id in cancelled)
    net_sales = gross - reversed_total

    by_category = dict.fromkeys(CATEGORIES, 0)
    for category, amount in db.execute(
        select(Expense.category, func.coalesce(func.sum(Expense.amount_paise), 0))
        .where(Expense.shop_id == shop_id, Expense.spent_on >= start, Expense.spent_on <= end)
        .group_by(Expense.category)
    ):
        by_category[category] = int(amount)
    expense_count = int(db.scalar(
        select(func.count()).select_from(Expense).where(
            Expense.shop_id == shop_id, Expense.kind == "expense", Expense.spent_on >= start, Expense.spent_on <= end,
            Expense.id.not_in(select(Expense.reverses_id).where(Expense.shop_id == shop_id,
                                                                Expense.reverses_id.is_not(None))))
    ) or 0)  # fmt: skip
    expenses = sum(by_category.values())
    purchases = int(db.scalar(
        select(func.coalesce(func.sum(Purchase.total_paise), 0)).where(
            Purchase.shop_id == shop_id, Purchase.purchased_on >= start, Purchase.purchased_on <= end)
    ) or 0)  # fmt: skip

    profit_known = without_cost == 0 and unknown_sales == 0 and unknown_lines == 0
    gross_profit = net_sales - cogs if profit_known else None
    net_profit = gross_profit - expenses if gross_profit is not None else None
    no_activity = not sales and not sale_reversals and expenses == 0 and expense_count == 0
    if no_activity:
        result = "no_activity"
    elif net_profit is None:
        result = "unknown"
    else:
        result = "profit" if net_profit > 0 else "loss" if net_profit < 0 else "break_even"

    products = []
    for product_id, f in per_product.items():
        if f.sales == 0 and f.cost == 0 and f.quantity_milli == 0:
            continue
        p = book.products.get(product_id)
        known = product_id not in products_without_cost
        products.append({
            "product_id": product_id, "name": p.name if p else str(product_id), "unit": p.unit if p else "piece",
            "quantity_milli": f.quantity_milli, "sales_paise": f.sales,
            "cost_paise": f.cost if known else None, "profit_paise": f.sales - f.cost if known else None,
        })  # fmt: skip
    products.sort(key=lambda x: (x["profit_paise"] is None, -(x["profit_paise"] or 0), -x["sales_paise"], x["name"].lower()))

    return {
        "sales": {
            "net_sales_paise": net_sales, "gross_sales_paise": gross, "reversed_sales_paise": reversed_total,
            "sale_count": len(sales), "reversal_count": len(sale_reversals), "credit_paise": credit,
        },
        "cost_of_goods_paise": cogs if profit_known else None,
        "known_cost_of_goods_paise": cogs,
        "gross_profit_paise": gross_profit,
        "expenses": {"total_paise": expenses, "count": expense_count, "by_category": by_category},
        "total_costs_paise": cogs + expenses if profit_known else None,
        "net_profit_paise": net_profit,
        "profit_known": profit_known,
        "result": result,
        "cost_coverage": {
            "sales_without_cost_paise": without_cost,
            "sales_without_products": unknown_sales,
            "lines_without_cost": unknown_lines,
            "products_without_cost": sorted(
                (book.products[i].name for i in products_without_cost if i in book.products), key=str.lower),
        },  # fmt: skip
        "purchases_paise": purchases,
        "products": products,
    }


def month_figures(db: Session, shop_id: int, first: date, today: date, timezone: str, book: CostBook) -> dict[str, Any]:
    last = month_end(first)
    is_current = first <= today <= last
    to = min(last, today)
    body = period_figures(db, shop_id, first, to, timezone, book)
    return {
        "month": f"{first.year:04d}-{first.month:02d}", "from": first.isoformat(), "to": to.isoformat(),
        "days": (to - first).days + 1, "days_in_month": last.day, "is_current": is_current, **body,
    }  # fmt: skip


# --- Explanation ----------------------------------------------------------------------------------

def _share(part: int, whole: int) -> int:
    """Paise of `part` in every ₹100 (10 000 paise) of `whole`."""
    return _round_div(part * 10_000, whole)


def _percent(change: int, base: int) -> int | None:
    return _round_div(change * 100, base) if base > 0 else None


def explain(current: dict[str, Any], previous: dict[str, Any]) -> list[dict[str, Any]]:
    """Reasons for the month's result, each from the figures above. Nothing is guessed: a reason is
    listed only when the data supports it. `effect` says whether it helped or hurt the result."""
    reasons: list[dict[str, Any]] = []
    cur_sales, prev_sales = current["sales"]["net_sales_paise"], previous["sales"]["net_sales_paise"]
    cur_exp, prev_exp = current["expenses"]["total_paise"], previous["expenses"]["total_paise"]

    if not current["profit_known"]:
        c = current["cost_coverage"]
        reasons.append({"code": "costs_unknown", "effect": "info", "amount_paise": c["sales_without_cost_paise"],
                        "count": c["sales_without_products"], "products": c["products_without_cost"]})
    if cur_sales == 0 and cur_exp > 0:
        reasons.append({"code": "no_sales_with_expenses", "effect": "hurt", "amount_paise": cur_exp})

    if cur_sales != prev_sales and (cur_sales or prev_sales):
        change = cur_sales - prev_sales
        reasons.append({"code": "sales_up" if change > 0 else "sales_down", "effect": "helped" if change > 0 else "hurt",
                        "current_paise": cur_sales, "previous_paise": prev_sales, "change_paise": abs(change),
                        "percent": _percent(abs(change), prev_sales)})  # fmt: skip

    if current["profit_known"] and previous["profit_known"] and cur_sales > 0 and prev_sales > 0:
        cur_share = _share(current["cost_of_goods_paise"], cur_sales)
        prev_share = _share(previous["cost_of_goods_paise"], prev_sales)
        if abs(cur_share - prev_share) >= SHARE_THRESHOLD:
            up = cur_share > prev_share
            reasons.append({"code": "product_costs_up" if up else "product_costs_down", "effect": "hurt" if up else "helped",
                            "current_per_100_paise": cur_share, "previous_per_100_paise": prev_share})  # fmt: skip

    if cur_exp != prev_exp:
        change = cur_exp - prev_exp
        deltas = {k: current["expenses"]["by_category"][k] - previous["expenses"]["by_category"][k] for k in CATEGORIES}
        same_way = [k for k in CATEGORIES if deltas[k] * change > 0]
        top = max(same_way, key=lambda k: (abs(deltas[k]), -CATEGORIES.index(k))) if same_way else None
        reasons.append({"code": "expenses_up" if change > 0 else "expenses_down", "effect": "hurt" if change > 0 else "helped",
                        "current_paise": cur_exp, "previous_paise": prev_exp, "change_paise": abs(change),
                        "category": top, "category_change_paise": abs(deltas[top]) if top else None})  # fmt: skip

    known = [p for p in current["products"] if p["profit_paise"] is not None and p["sales_paise"] > 0]
    if known:
        best = max(known, key=lambda p: (p["profit_paise"], p["name"].lower()))
        if best["profit_paise"] > 0:
            reasons.append({"code": "top_product", "effect": "helped", "product": best["name"],
                            "profit_paise": best["profit_paise"], "sales_paise": best["sales_paise"]})
        below = [p["name"] for p in known if p["profit_paise"] < 0]
        if below:
            reasons.append({"code": "sold_below_cost", "effect": "hurt", "products": sorted(below, key=str.lower)})
        elif len(known) > 1 and current["gross_profit_paise"] is not None and cur_sales > 0:
            overall = _share(current["gross_profit_paise"], cur_sales)
            low = min(known, key=lambda p: (_share(p["profit_paise"], p["sales_paise"]), p["name"].lower()))
            low_share = _share(low["profit_paise"], low["sales_paise"])
            if low is not best and overall - low_share >= SHARE_THRESHOLD:
                reasons.append({"code": "low_margin_product", "effect": "hurt", "product": low["name"],
                                "per_100_paise": low_share, "overall_per_100_paise": overall})

    order = {"info": 0, "hurt": 1, "helped": 1}
    if current["result"] == "profit":
        order = {"info": 0, "helped": 1, "hurt": 2}
    elif current["result"] == "loss":
        order = {"info": 0, "hurt": 1, "helped": 2}
    return sorted(reasons, key=lambda r: order[r["effect"]])


# --- The report -----------------------------------------------------------------------------------

def monthly_report(
    db: Session, shop_id: int, *, month: str | None, history: int, today: date, timezone: str
) -> dict[str, Any]:
    current_first = month_start(today.year, today.month)
    selected = month_start(*parse_month(month)) if month else current_first
    if selected > current_first:
        raise DomainError(
            "MONTH_IN_FUTURE", "Business performance is shown only for months up to this one.",
            details={"month": month, "current_month": current_first.isoformat()[:7]},
        )  # fmt: skip
    book = CostBook(db, shop_id)
    firsts = [add_months(selected, -i) for i in range(history, -1, -1)]
    months = [month_figures(db, shop_id, f, today, timezone, book) for f in firsts]
    chosen = months[-1]

    prev_first = add_months(selected, -1)
    if chosen["is_current"]:
        # The month is not over: compare with the same days of the previous month.
        prev_last = month_end(prev_first)
        cmp_end = min(prev_first + timedelta(days=chosen["days"] - 1), prev_last)
        compare = period_figures(db, shop_id, prev_first, cmp_end, timezone, book)
        compare_basis = "same_days"
    else:
        cmp_end = month_end(prev_first)
        compare = months[-2] if len(months) > 1 else period_figures(db, shop_id, prev_first, cmp_end, timezone, book)
        compare_basis = "full_month"
    comparison = {
        "basis": compare_basis, "month": prev_first.isoformat()[:7], "from": prev_first.isoformat(),
        "to": cmp_end.isoformat(),
        "net_sales_paise": compare["sales"]["net_sales_paise"],
        "sales_change_paise": chosen["sales"]["net_sales_paise"] - compare["sales"]["net_sales_paise"],
        "sales_change_percent": _percent(
            chosen["sales"]["net_sales_paise"] - compare["sales"]["net_sales_paise"], compare["sales"]["net_sales_paise"]),
        "expenses_paise": compare["expenses"]["total_paise"],
        "net_profit_paise": compare["net_profit_paise"],
        "profit_known": compare["profit_known"],
    }  # fmt: skip
    return {
        "timezone": timezone,
        "today": today.isoformat(),
        "selected": chosen,
        "comparison": comparison,
        "reasons": explain(chosen, compare),
        "months": [{k: m[k] for k in m if k != "products"} for m in months],
        "basis": {
            "gross_profit": "Total sales − cost of the products sold.",
            "net_profit": "Gross profit − other shop expenses.",
            "sales": "Confirmed sales recorded in the month, less sales reversed in the month (as in the daily "
                     "report). Udhaar sales count as sales; customer payments are not sales.",
            "cost_of_goods": "For each product sold: quantity × the average cost of the stock on the shelf when it "
                             "was sold (purchases at what you paid, opening stock at the product's cost price).",
            "expenses": "Expenses dated in the month, less their reversals. Stock purchases are not expenses.",
            "unknown_cost": "If any sale has no products or a product has no known cost, profit is not shown.",
        },
    }
