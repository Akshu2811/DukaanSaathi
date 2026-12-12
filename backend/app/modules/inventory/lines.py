"""Product lines for purchases and sales (Round 3 Module 2): checks, stock effect and movements.

A line names a product, a quantity (integer thousandths) and its total in paise. Planning
validates every line and computes the stock before and after, writing nothing; writing adds one
stock movement per stock-tracked line inside the caller's transaction (no commit here). Products
that do not track stock are allowed and get no movement (approved decision 1).

A sale of a stock-tracked product larger than the stock on hand is refused with
STOCK_INSUFFICIENT (approved decision 1). A purchase only adds stock.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from sqlalchemy.orm import Session

from app.core.errors import DomainError
from app.core.quantity import (
    MAX_QUANTITY_MILLI,
    format_quantity,
    require_quantity_in_range,
    require_whole_units,
)
from app.modules.inventory.models import StockMovement
from app.modules.inventory.stock import stock_levels
from app.modules.products.models import Product
from app.modules.products.service import get_product

MAX_LINES = 50
Direction = Literal["purchase", "sale"]


@dataclass(frozen=True)
class LineSpec:
    product_id: int
    quantity_milli: int
    line_total_paise: int


@dataclass(frozen=True)
class PlannedLine:
    product: Product
    quantity_milli: int
    line_total_paise: int
    tracked: bool
    stock_before_milli: int | None  # None for a product that does not track stock
    stock_after_milli: int | None


def plan_lines(db: Session, shop_id: int, lines: list[LineSpec], direction: Direction) -> list[PlannedLine]:
    if not lines:
        raise DomainError("LINES_REQUIRED", "At least one product line is required.")
    if len(lines) > MAX_LINES:
        raise DomainError("TOO_MANY_LINES", f"At most {MAX_LINES} product lines are allowed.")
    ids = [line.product_id for line in lines]
    if len(set(ids)) != len(ids):
        raise DomainError(
            "DUPLICATE_PRODUCT_LINE",
            "Each product may appear only once. Combine the quantities into one line.",
        )
    levels = stock_levels(db, shop_id, ids)
    planned: list[PlannedLine] = []
    for line in lines:
        product = get_product(db, shop_id, line.product_id)  # 404 PRODUCT_NOT_FOUND across shops
        if not product.is_active:
            raise DomainError(
                "PRODUCT_INACTIVE", f"{product.name} is inactive.", details={"product_id": product.id}
            )
        # Whether or not stock is tracked, and at preview and at confirmation alike.
        require_quantity_in_range(line.quantity_milli, field="quantity_milli")
        if product.whole_units_only:
            require_whole_units(line.quantity_milli, field="quantity_milli")
        if not product.track_stock:
            planned.append(PlannedLine(product, line.quantity_milli, line.line_total_paise, False, None, None))
            continue
        before = levels.get(product.id, 0)
        after = before + line.quantity_milli if direction == "purchase" else before - line.quantity_milli
        if after < 0:
            raise DomainError(
                "STOCK_INSUFFICIENT",
                f"Only {format_quantity(before)} {product.unit} of {product.name} in stock.",
                details={
                    "product_id": product.id,
                    "product_name": product.name,
                    "unit": product.unit,
                    "stock_milli": before,
                    "quantity_milli": line.quantity_milli,
                    "stock_text": f"{format_quantity(before)} {product.unit}",
                },
            )
        if after > MAX_QUANTITY_MILLI:
            raise DomainError("QUANTITY_TOO_LARGE", "The stock level would be too large.")
        planned.append(PlannedLine(product, line.quantity_milli, line.line_total_paise, True, before, after))
    return planned


def write_movements(
    db: Session,
    shop_id: int,
    planned: list[PlannedLine],
    *,
    direction: Direction,
    key_prefix: str,
    now: datetime,
) -> list[StockMovement | None]:
    """One movement per stock-tracked line, in the caller's transaction (flushed, not committed).
    Keys contain ':' (never allowed in a client idempotency key), so they cannot collide."""
    out: list[StockMovement | None] = []
    for n, line in enumerate(planned, start=1):
        if not line.tracked:
            out.append(None)
            continue
        delta = line.quantity_milli if direction == "purchase" else -line.quantity_milli
        movement = StockMovement(
            shop_id=shop_id,
            product_id=line.product.id,
            kind=direction,
            quantity_delta_milli=delta,
            idempotency_key=f"{key_prefix}:{n}",
            created_at=now,
        )
        db.add(movement)
        out.append(movement)
    db.flush()
    return out


def reverse_movements(
    db: Session,
    shop_id: int,
    movements: list[StockMovement],
    *,
    reason: str,
    key_prefix: str,
    now: datetime,
    allow_negative: bool,
) -> list[StockMovement]:
    """Undo purchase or sale movements with reversal movements. Undoing a purchase removes stock,
    which is refused if it would go below zero (the goods were already sold)."""
    if not movements:
        return []
    levels = stock_levels(db, shop_id, [m.product_id for m in movements])
    out = []
    for n, original in enumerate(movements, start=1):
        after = levels.get(original.product_id, 0) - original.quantity_delta_milli
        if after < 0 and not allow_negative:
            product = db.get(Product, original.product_id)
            raise DomainError(
                "STOCK_WOULD_GO_NEGATIVE",
                f"{product.name if product else 'This product'} would have less than zero stock. "
                "Some of it has already been sold or adjusted.",
                details={
                    "product_id": original.product_id,
                    "stock_milli": levels.get(original.product_id, 0),
                    "stock_after_milli": after,
                },
            )
        levels[original.product_id] = after
        movement = StockMovement(
            shop_id=shop_id,
            product_id=original.product_id,
            kind="reversal",
            quantity_delta_milli=-original.quantity_delta_milli,
            reason=reason,
            reverses_id=original.id,
            idempotency_key=f"{key_prefix}:{n}",
            created_at=now,
        )
        db.add(movement)
        out.append(movement)
    db.flush()
    return out
