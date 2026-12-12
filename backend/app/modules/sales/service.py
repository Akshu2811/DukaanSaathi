"""Product lines on ledger sales (Round 3 Module 2). Called only by the ledger, inside the
ledger's own transaction: this module never commits.

- The line totals must add up to the sale total.
- A stock-tracked product cannot be sold beyond the stock on hand (STOCK_INSUFFICIENT).
- Each stock-tracked line adds one negative 'sale' movement; reversing the sale adds reversal
  movements that put the stock back.
A sale without lines is exactly the Round 2 sale: nothing here runs.
"""

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import DomainError
from app.modules.audit import service as audit
from app.modules.inventory import lines as stock_lines
from app.modules.inventory.lines import LineSpec, PlannedLine
from app.modules.inventory.models import StockMovement
from app.modules.sales.models import SaleLine


def plan(db: Session, shop_id: int, lines: list[LineSpec], total_paise: int) -> list[PlannedLine]:
    planned = stock_lines.plan_lines(db, shop_id, lines, "sale")
    line_sum = sum(x.line_total_paise for x in planned)
    if line_sum != total_paise:
        raise DomainError(
            "SALE_LINES_TOTAL_MISMATCH",
            "The product lines must add up to the sale total.",
            details={"total_paise": total_paise, "lines_total_paise": line_sum},
        )
    return planned


def write(db: Session, shop_id: int, transaction_id: int, planned: list[PlannedLine], *, now: datetime) -> list[SaleLine]:
    movements = stock_lines.write_movements(
        db, shop_id, planned, direction="sale", key_prefix=f"sale:{transaction_id}", now=now
    )
    rows = [
        SaleLine(
            shop_id=shop_id,
            transaction_id=transaction_id,
            product_id=line.product.id,
            quantity_milli=line.quantity_milli,
            line_total_paise=line.line_total_paise,
            movement_id=movement.id if movement is not None else None,
        )
        for line, movement in zip(planned, movements, strict=True)
    ]
    db.add_all(rows)
    db.flush()
    audit.record(
        db, shop_id=shop_id, action="sale.lines_recorded", entity_type="transaction", entity_id=transaction_id, now=now,
        after={"lines": [
            {"product_id": x.product.id, "quantity_milli": x.quantity_milli, "line_total_paise": x.line_total_paise,
             "stock_after_milli": x.stock_after_milli}
            for x in planned
        ]},
    )  # fmt: skip
    return rows


def lines_of(db: Session, shop_id: int, transaction_id: int) -> list[SaleLine]:
    return list(
        db.scalars(
            select(SaleLine)
            .where(SaleLine.shop_id == shop_id, SaleLine.transaction_id == transaction_id)
            .order_by(SaleLine.id)
        )
    )


def line_key(lines: list[LineSpec] | list[SaleLine]) -> list[tuple[int, int, int]]:
    return [(x.product_id, x.quantity_milli, x.line_total_paise) for x in lines]


def restore_stock(
    db: Session, shop_id: int, original_id: int, reversal_id: int, *, reason: str, now: datetime
) -> list[StockMovement]:
    """Reversing a sale puts its goods back in stock (never fails: stock only goes up)."""
    ids = [x.movement_id for x in lines_of(db, shop_id, original_id) if x.movement_id is not None]
    if not ids:
        return []
    movements = list(db.scalars(select(StockMovement).where(StockMovement.id.in_(ids)).order_by(StockMovement.id)))
    out = stock_lines.reverse_movements(
        db, shop_id, movements, reason=reason, key_prefix=f"sale-reversal:{reversal_id}", now=now, allow_negative=True
    )
    audit.record(
        db, shop_id=shop_id, action="sale.stock_restored", entity_type="transaction", entity_id=original_id, now=now,
        after={"reversal_id": reversal_id, "movement_ids": [m.id for m in out]},
    )  # fmt: skip
    return out
