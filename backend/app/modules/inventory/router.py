from fastapi import APIRouter, Response

from app.core.clock import Now
from app.core.db import DbSession
from app.core.limits import DbId
from app.modules.inventory import service
from app.modules.inventory.models import StockMovement
from app.modules.inventory.schemas import (
    AdjustmentCommit,
    AdjustmentInput,
    MovementHistoryOut,
    MovementOut,
    MovementReversalCommit,
    MovementReversalInput,
    RecordMovementOut,
    StockPreviewOut,
)
from app.modules.products.schemas import ProductBrief
from app.modules.shops.deps import ShopId

router = APIRouter(tags=["inventory"])


def _result(result: service.MovementResult, response: Response) -> RecordMovementOut:
    # 201 when a movement was created; 200 when an idempotent retry returns the existing one.
    response.status_code = 200 if result.replayed else 201
    movement = MovementOut.model_validate(result.movement)
    if not result.replayed:
        movement.stock_after_milli = result.stock_milli
    return RecordMovementOut(
        movement=movement,
        stock_milli=result.stock_milli,
        replayed=result.replayed,
    )


def _adjustment_args(body: AdjustmentInput) -> dict:
    return {
        "product_id": body.product_id,
        "kind": body.kind,
        "quantity_milli": body.quantity_milli,
        "delta_milli": body.delta_milli,
        "counted_milli": body.counted_milli,
        "reason": body.reason,
    }


@router.post("/inventory/adjustments/preview", response_model=StockPreviewOut)
def preview_adjustment(body: AdjustmentInput, db: DbSession, shop_id: ShopId) -> StockPreviewOut:
    """Opening stock or a stock adjustment, checked and shown; nothing is saved."""
    plan = service.plan_adjustment(db, shop_id, **_adjustment_args(body))
    return StockPreviewOut(
        product=ProductBrief.model_validate(plan.product),
        kind=plan.kind,
        delta_milli=plan.delta_milli,
        counted_milli=plan.counted_milli,
        stock_before_milli=plan.stock_before_milli,
        stock_after_milli=plan.stock_after_milli,
        reason=plan.reason,
    )


@router.post("/inventory/adjustments", response_model=RecordMovementOut, status_code=201)
def record_adjustment(
    body: AdjustmentCommit, db: DbSession, shop_id: ShopId, now: Now, response: Response
) -> RecordMovementOut:
    result = service.record_adjustment(
        db, shop_id, idempotency_key=body.idempotency_key, now=now, **_adjustment_args(body)
    )
    return _result(result, response)


@router.post("/inventory/movements/{movement_id}/reversal/preview", response_model=StockPreviewOut)
def preview_reversal(
    movement_id: DbId, body: MovementReversalInput, db: DbSession, shop_id: ShopId
) -> StockPreviewOut:
    plan = service.plan_reversal(db, shop_id, movement_id=movement_id, reason=body.reason)
    return StockPreviewOut(
        product=ProductBrief.model_validate(plan.product),
        kind="reversal",
        delta_milli=-plan.original.quantity_delta_milli,
        counted_milli=None,
        stock_before_milli=plan.stock_before_milli,
        stock_after_milli=plan.stock_after_milli,
        reason=plan.reason,
        reverses_id=plan.original.id,
    )


@router.post("/inventory/movements/{movement_id}/reversal", response_model=RecordMovementOut, status_code=201)
def record_reversal(
    movement_id: DbId,
    body: MovementReversalCommit,
    db: DbSession,
    shop_id: ShopId,
    now: Now,
    response: Response,
) -> RecordMovementOut:
    result = service.record_reversal(
        db, shop_id, movement_id=movement_id, reason=body.reason, idempotency_key=body.idempotency_key, now=now
    )
    return _result(result, response)


@router.get("/products/{product_id}/movements", response_model=MovementHistoryOut)
def movement_history(product_id: DbId, db: DbSession, shop_id: ShopId) -> MovementHistoryOut:
    """Every stock movement of the product, newest first, with the stock after each one."""
    product, stock, entries = service.movement_history(db, shop_id, product_id)
    reversed_by = service.reversal_ids_for(db, shop_id, [m.id for m, _ in entries])
    return MovementHistoryOut(
        product=ProductBrief.model_validate(product),
        stock_milli=stock,
        movements=[_movement(m, after, reversed_by.get(m.id)) for m, after in entries],
    )


def _movement(movement: StockMovement, after: int, reversed_by: int | None) -> MovementOut:
    out = MovementOut.model_validate(movement)
    out.stock_after_milli = after
    out.reversed_by_id = reversed_by
    return out
