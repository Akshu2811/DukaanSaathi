"""Stock rules. In Round 3 Module 1 this is the only code that writes stock movements.

Every write follows the ledger's pattern: plan (validate, write nothing), then insert one
movement and its audit row in one transaction, under the SQLite write lock that every
transaction takes (BEGIN IMMEDIATE), so the stock check and the insert cannot interleave with
another request. A repeated confirmation with the same idempotency key returns the original
movement instead of changing stock twice.

Rules:
- Only stock-tracked, active products have stock movements.
- Opening stock is allowed only while a product has no movements at all.
- Stock never goes below zero.
- Products sold in whole units take whole quantities only.
"""

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, DomainError, NotFoundError
from app.core.idempotency import commit_or_conflict, find_replay
from app.core.quantity import MAX_QUANTITY_MILLI, require_whole_units
from app.modules.audit import service as audit
from app.modules.inventory.models import StockMovement
from app.modules.inventory.stock import has_movements, stock_of
from app.modules.products.models import Product
from app.modules.products.service import get_product

_M = StockMovement
REVERSIBLE_KINDS = ("opening", "adjustment")


def _clean_reason(reason: str | None) -> str | None:
    if reason is None:
        return None
    text = " ".join(reason.split())
    return text or None


def _stockable(db: Session, shop_id: int, product_id: int) -> Product:
    product = get_product(db, shop_id, product_id)
    if not product.is_active:
        raise DomainError(
            "PRODUCT_INACTIVE", f"{product.name} is inactive.", details={"product_id": product.id}
        )
    if not product.track_stock:
        raise DomainError(
            "STOCK_NOT_TRACKED",
            f"Stock is not tracked for {product.name}.",
            details={"product_id": product.id},
        )
    return product


def _check_result(product: Product, before: int, after: int) -> None:
    if after < 0:
        raise DomainError(
            "STOCK_WOULD_GO_NEGATIVE",
            f"{product.name} would have less than zero stock.",
            details={"product_id": product.id, "stock_milli": before, "stock_after_milli": after},
        )
    if after > MAX_QUANTITY_MILLI:
        raise DomainError("QUANTITY_TOO_LARGE", "The stock level would be too large.")


@dataclass(frozen=True)
class AdjustmentPlan:
    product: Product
    kind: str
    delta_milli: int
    counted_milli: int | None
    reason: str | None
    stock_before_milli: int
    stock_after_milli: int


def plan_adjustment(
    db: Session,
    shop_id: int,
    *,
    product_id: int,
    kind: str,
    quantity_milli: int | None = None,
    delta_milli: int | None = None,
    counted_milli: int | None = None,
    reason: str | None = None,
) -> AdjustmentPlan:
    product = _stockable(db, shop_id, product_id)
    clean = _clean_reason(reason)
    before = stock_of(db, shop_id, product.id)
    if kind == "opening":
        assert quantity_milli is not None
        if has_movements(db, shop_id, product.id):
            raise ConflictError(
                "OPENING_STOCK_EXISTS",
                f"{product.name} already has stock history. Record an adjustment instead.",
                details={"product_id": product.id, "stock_milli": before},
            )
        delta = quantity_milli
    else:
        if clean is None:
            raise DomainError("ADJUSTMENT_REASON_REQUIRED", "A reason is required for a stock adjustment.")
        if counted_milli is not None:
            delta = counted_milli - before
        else:
            assert delta_milli is not None
            delta = delta_milli
        if delta == 0:
            raise DomainError(
                "ADJUSTMENT_NO_CHANGE",
                "The stock is already at that quantity; nothing to adjust.",
                details={"stock_milli": before},
            )
    if product.whole_units_only:
        for field, value in (("quantity", delta), ("counted_milli", counted_milli)):
            if value is not None:
                require_whole_units(value, field=field)
    _check_result(product, before, before + delta)
    return AdjustmentPlan(product, kind, delta, counted_milli, clean, before, before + delta)


@dataclass(frozen=True)
class MovementResult:
    movement: StockMovement
    stock_milli: int
    replayed: bool


def _replayed(db: Session, shop_id: int, movement: StockMovement) -> MovementResult:
    return MovementResult(movement, stock_of(db, shop_id, movement.product_id), replayed=True)


def record_adjustment(
    db: Session,
    shop_id: int,
    *,
    product_id: int,
    kind: str,
    idempotency_key: str,
    now: datetime,
    quantity_milli: int | None = None,
    delta_milli: int | None = None,
    counted_milli: int | None = None,
    reason: str | None = None,
) -> MovementResult:
    clean = _clean_reason(reason)

    def same(m: StockMovement) -> bool:
        if m.kind != kind or m.product_id != product_id or m.reason != clean:
            return False
        if kind == "opening":
            return m.quantity_delta_milli == quantity_milli
        if counted_milli is not None:
            return m.counted_milli == counted_milli
        return m.counted_milli is None and m.quantity_delta_milli == delta_milli

    replay = find_replay(db, StockMovement, shop_id, idempotency_key, same)
    if replay is not None:
        return _replayed(db, shop_id, replay)

    plan = plan_adjustment(
        db, shop_id, product_id=product_id, kind=kind, quantity_milli=quantity_milli,
        delta_milli=delta_milli, counted_milli=counted_milli, reason=reason,
    )
    movement = StockMovement(
        shop_id=shop_id,
        product_id=plan.product.id,
        kind=plan.kind,
        quantity_delta_milli=plan.delta_milli,
        counted_milli=plan.counted_milli,
        reason=plan.reason,
        idempotency_key=idempotency_key,
        created_at=now,
    )
    db.add(movement)
    db.flush()
    audit.record(
        db, shop_id=shop_id, action=f"stock.{plan.kind}", entity_type="stock_movement",
        entity_id=movement.id, now=now,
        before={"stock_milli": plan.stock_before_milli},
        after={
            "product_id": plan.product.id, "stock_milli": plan.stock_after_milli,
            "delta_milli": plan.delta_milli, "counted_milli": plan.counted_milli, "reason": plan.reason,
        },
    )
    commit_or_conflict(db)
    return MovementResult(movement, plan.stock_after_milli, replayed=False)


# --- Reversals ---------------------------------------------------------------------------


def get_movement(db: Session, shop_id: int, movement_id: int) -> StockMovement:
    movement = db.scalar(select(_M).where(_M.shop_id == shop_id, _M.id == movement_id))
    if movement is None:
        raise NotFoundError(
            "MOVEMENT_NOT_FOUND",
            f"Stock movement {movement_id} was not found.",
            details={"movement_id": movement_id},
        )
    return movement


def reversal_ids_for(db: Session, shop_id: int, ids: list[int]) -> dict[int, int]:
    if not ids:
        return {}
    rows = db.execute(select(_M.reverses_id, _M.id).where(_M.shop_id == shop_id, _M.reverses_id.in_(ids)))
    return {original: reversal for original, reversal in rows if original is not None}


@dataclass(frozen=True)
class ReversalPlan:
    original: StockMovement
    product: Product
    reason: str
    stock_before_milli: int
    stock_after_milli: int


def plan_reversal(db: Session, shop_id: int, *, movement_id: int, reason: str) -> ReversalPlan:
    original = get_movement(db, shop_id, movement_id)
    if original.kind not in REVERSIBLE_KINDS:
        # Sale and purchase movements are undone by reversing the sale or purchase (Module 2).
        raise DomainError(
            "MOVEMENT_NOT_REVERSIBLE",
            "Only opening stock and adjustments can be reversed here.",
            details={"kind": original.kind},
        )
    existing = reversal_ids_for(db, shop_id, [original.id]).get(original.id)
    if existing is not None:
        raise ConflictError(
            "ALREADY_REVERSED",
            f"Stock movement {original.id} has already been reversed.",
            details={"reversal_id": existing},
        )
    clean = _clean_reason(reason)
    if clean is None:
        raise DomainError("REVERSAL_REASON_REQUIRED", "A reason is required for a reversal.")
    product = _stockable(db, shop_id, original.product_id)
    before = stock_of(db, shop_id, product.id)
    after = before - original.quantity_delta_milli
    _check_result(product, before, after)
    return ReversalPlan(original, product, clean, before, after)


def record_reversal(
    db: Session, shop_id: int, *, movement_id: int, reason: str, idempotency_key: str, now: datetime
) -> MovementResult:
    replay = find_replay(
        db, StockMovement, shop_id, idempotency_key,
        lambda m: m.kind == "reversal" and m.reverses_id == movement_id,
    )
    if replay is not None:
        return _replayed(db, shop_id, replay)
    plan = plan_reversal(db, shop_id, movement_id=movement_id, reason=reason)
    movement = StockMovement(
        shop_id=shop_id,
        product_id=plan.product.id,
        kind="reversal",
        quantity_delta_milli=-plan.original.quantity_delta_milli,
        counted_milli=None,
        reason=plan.reason,
        reverses_id=plan.original.id,
        idempotency_key=idempotency_key,
        created_at=now,
    )
    db.add(movement)
    db.flush()
    audit.record(
        db, shop_id=shop_id, action="stock.reversal", entity_type="stock_movement",
        entity_id=movement.id, now=now,
        before={"stock_milli": plan.stock_before_milli},
        after={
            "product_id": plan.product.id, "stock_milli": plan.stock_after_milli,
            "reverses_id": plan.original.id, "reason": plan.reason,
        },
    )
    commit_or_conflict(db)
    return MovementResult(movement, plan.stock_after_milli, replayed=False)


# --- Reads -------------------------------------------------------------------------------


def movement_history(
    db: Session, shop_id: int, product_id: int
) -> tuple[Product, int, list[tuple[StockMovement, int]]]:
    """Every movement of the product, newest first, each with the stock after it."""
    product = get_product(db, shop_id, product_id)
    rows = list(db.scalars(select(_M).where(_M.shop_id == shop_id, _M.product_id == product.id).order_by(_M.id)))
    running = 0
    entries: list[tuple[StockMovement, int]] = []
    for movement in rows:
        running += movement.quantity_delta_milli
        entries.append((movement, running))
    entries.reverse()
    return product, running, entries
