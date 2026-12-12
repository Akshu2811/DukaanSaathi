"""SmartStock: read-only, explainable stock intelligence (Day 2, Phase 2).

Sources (nothing new is stored, nothing is written):
- Stock on hand: `inventory.stock.stock_levels`, the sum of the product's stock movements.
- Units sold: the product's confirmed `sale` stock movements (written only when a sale with
  product lines is confirmed) that have no `reversal` movement pointing at them. Pending
  previews write no movement; purchases, opening stock and adjustments are other kinds.
- Business dates: `reports.service.business_date` / `business_day_bounds` (the shop timezone).

Formulas (integer arithmetic only; quantities are thousandths of the unit):
- window = the last LOOKBACK_DAYS business days, today included: [today − 29, today].
- observed_start = max(window start, business date of the product's first stock movement).
- days_observed = (today − observed_start) + 1; 0 when the product has no movement at all.
- units_sold = Σ −quantity_delta over un-reversed sale movements created from observed_start
  00:00 up to now (at most up to `now`, so a later clock never counts the future).
- average_daily = units_sold / days_observed, rounded half up to a thousandth; only when
  days_observed ≥ MIN_HISTORY_DAYS, otherwise "insufficient_history" (no average).
- days_remaining = floor(stock × days_observed / units_sold) (rounded down: never optimistic);
  estimated_date = today + days_remaining. An estimate from past sales, never a guarantee.
- reorder quantity = threshold − stock when stock < threshold (rounded up to a whole unit for
  whole-unit products). No threshold → no quantity. No lead time or future demand is assumed.
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, aliased

from app.core.errors import ConflictError
from app.core.quantity import MILLI, format_quantity
from app.modules.inventory.models import StockMovement
from app.modules.inventory.stock import stock_levels
from app.modules.products.models import Product
from app.modules.products.service import get_product
from app.modules.reports.service import business_date, business_day_bounds

LOOKBACK_DAYS = 30
MIN_HISTORY_DAYS = 7
NOTES = [
    "Read-only: SmartStock never records a sale or purchase and never changes stock.",
    "Units sold count only confirmed sales with product lines that were not reversed.",
    f"Averages use the last {LOOKBACK_DAYS} business days, from the product's first stock entry; "
    f"at least {MIN_HISTORY_DAYS} days are needed for an estimate.",
    "Stockout dates are estimates from past sales, not guarantees; supplier lead times and future "
    "demand are not assumed.",
    "Reorder quantities only bring stock back to the low-stock threshold you set.",
]
_STATUS_ORDER = {"out_of_stock": 0, "low_stock": 1, "no_threshold": 2, "above_threshold": 3}


@dataclass(frozen=True)
class Window:
    today: date
    start: date
    now: datetime
    timezone: str


def window_for(now: datetime, timezone: str) -> Window:
    today = business_date(now, timezone)
    return Window(today=today, start=today - timedelta(days=LOOKBACK_DAYS - 1), now=now, timezone=timezone)


def _qty(milli: int, unit: str) -> str:
    return f"{format_quantity(milli)} {unit}"


def _first_stock_dates(db: Session, shop_id: int, ids: list[int], timezone: str) -> dict[int, date]:
    if not ids:
        return {}
    rows = db.execute(
        select(StockMovement.product_id, func.min(StockMovement.created_at))
        .where(StockMovement.shop_id == shop_id, StockMovement.product_id.in_(ids))
        .group_by(StockMovement.product_id)
    )
    return {pid: business_date(first, timezone) for pid, first in rows}


def _units_sold(db: Session, shop_id: int, since: dict[int, date], w: Window) -> dict[int, int]:
    """Un-reversed confirmed sale movements per product from its observed start up to now."""
    if not since:
        return {}
    reversal = aliased(StockMovement)
    reversed_ids = select(reversal.reverses_id).where(
        reversal.shop_id == shop_id, reversal.kind == "reversal", reversal.reverses_id.is_not(None)
    )
    earliest = business_day_bounds(min(since.values()), w.timezone)[0]
    rows = db.execute(
        select(StockMovement.product_id, StockMovement.quantity_delta_milli, StockMovement.created_at).where(
            StockMovement.shop_id == shop_id,
            StockMovement.kind == "sale",
            StockMovement.product_id.in_(list(since)),
            StockMovement.created_at >= earliest,
            StockMovement.created_at <= w.now,
            StockMovement.id.not_in(reversed_ids),
        )
    )
    sold: dict[int, int] = {}
    for pid, delta, created in rows:
        if business_date(created, w.timezone) >= since[pid]:
            sold[pid] = sold.get(pid, 0) - delta
    return sold


def _status(product: Product, stock: int) -> str:
    if stock <= 0:
        return "out_of_stock"
    threshold = product.low_stock_threshold_milli
    if threshold is None:
        return "no_threshold"
    return "low_stock" if stock <= threshold else "above_threshold"


def _sales(first: date | None, sold: int, w: Window) -> dict[str, Any]:
    if first is None:
        days, history = 0, "no_stock_history"
    else:
        days = (w.today - max(w.start, first)).days + 1
        history = "sufficient" if days >= MIN_HISTORY_DAYS else "insufficient_history"
    average = (2 * sold + days) // (2 * days) if history == "sufficient" else None
    return {
        "window_start": w.start, "window_end": w.today, "first_stock_date": first,
        "days_observed": days, "units_sold_milli": sold, "average_daily_sales_milli": average,
        "history": history,
    }


def _stockout(product: Product, stock: int, sales: dict[str, Any], w: Window) -> dict[str, Any]:
    unit = product.unit
    out: dict[str, Any] = {"days_remaining": None, "estimated_date": None, "is_estimate": True}
    if stock <= 0:
        return {**out, "state": "out_of_stock", "days_remaining": 0,
                "explanation": "Out of stock now."}
    if sales["history"] != "sufficient":
        return {**out, "state": "insufficient_history", "explanation": (
            f"Not enough history for an estimate: {sales['days_observed']} day(s) of stock records, "
            f"at least {MIN_HISTORY_DAYS} are needed.")}
    sold, days = sales["units_sold_milli"], sales["days_observed"]
    if sold <= 0:
        return {**out, "state": "no_recent_sales", "explanation": (
            f"No confirmed sales in the last {days} day(s), so no stockout date can be estimated.")}
    remaining = (stock * days) // sold
    return {**out, "state": "estimated", "days_remaining": remaining,
            "estimated_date": w.today + timedelta(days=remaining), "explanation": (
                f"Estimate: {_qty(stock, unit)} in stock and {_qty(sold, unit)} sold in {days} day(s) "
                f"(about {_qty(sales['average_daily_sales_milli'], unit)} a day) last about {remaining} "
                "more day(s). Based on past sales only; not a guarantee.")}


def _reorder(product: Product, stock: int) -> dict[str, Any]:
    threshold, unit = product.low_stock_threshold_milli, product.unit
    if threshold is None:
        return {"state": "no_threshold", "quantity_milli": None, "explanation": (
            "No low-stock threshold is set for this product, so no reorder quantity is suggested. "
            "Set a threshold to get one.")}
    if stock < threshold:
        quantity = threshold - stock
        if product.whole_units_only and quantity % MILLI:
            quantity += MILLI - quantity % MILLI
        return {"state": "recommended", "quantity_milli": quantity, "explanation": (
            f"Stock is {_qty(stock, unit)}, below the low-stock threshold of {_qty(threshold, unit)}. "
            f"Buying {_qty(quantity, unit)} brings it back to the threshold. No purchase has been created.")}
    if stock == threshold:
        return {"state": "at_threshold", "quantity_milli": 0, "explanation": (
            f"Stock is exactly at the low-stock threshold of {_qty(threshold, unit)}; nothing is "
            "needed to reach it. No purchase has been created.")}
    return {"state": "not_needed", "quantity_milli": 0, "explanation": (
        f"Stock of {_qty(stock, unit)} is above the low-stock threshold of {_qty(threshold, unit)}.")}


def _entries(db: Session, shop_id: int, products: list[Product], w: Window) -> list[dict[str, Any]]:
    ids = [p.id for p in products]
    levels = stock_levels(db, shop_id, ids)
    firsts = _first_stock_dates(db, shop_id, ids, w.timezone)
    since = {pid: max(w.start, first) for pid, first in firsts.items()}
    sold = _units_sold(db, shop_id, since, w)
    result = []
    for p in products:
        stock = levels.get(p.id, 0)
        sales = _sales(firsts.get(p.id), sold.get(p.id, 0), w)
        result.append({
            "product_id": p.id, "code": p.code, "name": p.name, "unit": p.unit,
            "stock_milli": stock, "low_stock_threshold_milli": p.low_stock_threshold_milli,
            "stock_status": _status(p, stock), "sales": sales,
            "stockout": _stockout(p, stock, sales, w), "reorder": _reorder(p, stock),
        })
    return result


def overview(db: Session, shop_id: int, now: datetime, timezone: str) -> dict[str, Any]:
    w = window_for(now, timezone)
    products = list(db.scalars(
        select(Product).where(Product.shop_id == shop_id, Product.is_active.is_(True), Product.track_stock.is_(True))
        .order_by(Product.name_key, Product.id)
    ))
    entries = sorted(_entries(db, shop_id, products, w), key=lambda e: _STATUS_ORDER[e["stock_status"]])
    statuses = [e["stock_status"] for e in entries]
    summary = {
        "tracked_products": len(entries),
        "low_stock": statuses.count("low_stock"),
        "out_of_stock": statuses.count("out_of_stock"),
        "no_threshold": statuses.count("no_threshold"),
        "with_stockout_estimate": sum(e["stockout"]["state"] == "estimated" for e in entries),
        "reorder_recommended": sum(e["reorder"]["state"] == "recommended" for e in entries),
    }
    if not entries:
        empty = "no_products"
    elif not any(e["sales"]["units_sold_milli"] for e in entries):
        empty = "no_sales_history"
    else:
        empty = None
    return {
        "as_of": w.today, "timezone": timezone, "lookback_days": LOOKBACK_DAYS,
        "min_history_days": MIN_HISTORY_DAYS, "summary": summary, "empty_state": empty,
        "products": entries, "notes": NOTES,
    }


def product_detail(db: Session, shop_id: int, product_id: int, now: datetime, timezone: str) -> dict[str, Any]:
    product = get_product(db, shop_id, product_id)  # PRODUCT_NOT_FOUND for another shop's product
    if not product.is_active or not product.track_stock:
        reason = "inactive" if not product.is_active else "not_tracked"
        raise ConflictError(
            "SMARTSTOCK_NOT_ELIGIBLE",
            "SmartStock covers only active products whose stock is tracked.",
            details={"product_id": product_id, "reason": reason},
        )
    return _entries(db, shop_id, [product], window_for(now, timezone))[0]
