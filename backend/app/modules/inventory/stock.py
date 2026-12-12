"""Stock-on-hand queries. Stock is always computed from the movements, never stored."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.inventory.models import StockMovement

_M = StockMovement


def stock_of(db: Session, shop_id: int, product_id: int) -> int:
    total = db.scalar(
        select(func.coalesce(func.sum(_M.quantity_delta_milli), 0)).where(
            _M.shop_id == shop_id, _M.product_id == product_id
        )
    )
    return int(total or 0)


def stock_levels(db: Session, shop_id: int, product_ids: list[int] | None = None) -> dict[int, int]:
    """product_id -> stock in milli-units, for products that have movements."""
    stmt = select(_M.product_id, func.sum(_M.quantity_delta_milli)).where(_M.shop_id == shop_id)
    if product_ids is not None:
        if not product_ids:
            return {}
        stmt = stmt.where(_M.product_id.in_(product_ids))
    return {pid: int(total) for pid, total in db.execute(stmt.group_by(_M.product_id))}


def has_movements(db: Session, shop_id: int, product_id: int) -> bool:
    return (
        db.scalar(select(_M.id).where(_M.shop_id == shop_id, _M.product_id == product_id).limit(1))
        is not None
    )
