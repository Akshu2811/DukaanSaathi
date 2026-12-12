from datetime import date, datetime

from fastapi import APIRouter, Query, Request, Response

from app.core.clock import Now
from app.core.db import DbSession
from app.core.limits import DbId
from app.modules.inventory.lines import LineSpec, PlannedLine
from app.modules.products.schemas import ProductBrief
from app.modules.purchases import service
from app.modules.purchases.models import Purchase
from app.modules.purchases.schemas import (
    LinePreviewOut,
    PurchaseCommit,
    PurchaseInput,
    PurchaseLineOut,
    PurchaseOut,
    PurchasePreviewOut,
    PurchaseResultOut,
    PurchaseReversalCommit,
    PurchaseReversalInput,
    PurchaseReversalPreviewOut,
)
from app.modules.reports.service import business_date
from app.modules.shops.deps import ShopId

router = APIRouter(tags=["purchases"])


def today(request: Request, now: datetime) -> date:
    return business_date(now, request.app.state.settings.business_timezone)


def specs(body: PurchaseInput) -> list[LineSpec]:
    return [LineSpec(x.product_id, x.quantity_milli, x.line_total_paise) for x in body.lines]


def line_preview(line: PlannedLine) -> LinePreviewOut:
    return LinePreviewOut(
        product=ProductBrief.model_validate(line.product),
        quantity_milli=line.quantity_milli,
        line_total_paise=line.line_total_paise,
        track_stock=line.tracked,
        stock_before_milli=line.stock_before_milli,
        stock_after_milli=line.stock_after_milli,
    )


def purchase_out(db: DbSession, shop_id: int, purchase: Purchase) -> PurchaseOut:
    from app.modules.products.models import Product

    reversed_by = service.reversal_ids_for(db, shop_id, [purchase.id]).get(purchase.id)
    return PurchaseOut(
        id=purchase.id,
        kind=purchase.kind,  # type: ignore[arg-type]
        supplier_name=purchase.supplier_name,
        purchased_on=purchase.purchased_on,
        total_paise=purchase.total_paise,
        paid_paise=purchase.paid_paise,
        paid_method=purchase.paid_method,
        payment_status=purchase.payment_status,
        outstanding_paise=purchase.outstanding_paise,
        note=purchase.note,
        reverses_id=purchase.reverses_id,
        reversed_by_id=reversed_by,
        reason=purchase.reason,
        created_at=purchase.created_at,
        lines=[
            PurchaseLineOut(
                id=line.id,
                product=ProductBrief.model_validate(db.get(Product, line.product_id)),
                quantity_milli=line.quantity_milli,
                line_total_paise=line.line_total_paise,
                movement_id=line.movement_id,
            )
            for line in purchase.lines
        ],
    )


@router.post("/purchases/preview", response_model=PurchasePreviewOut)
def preview_purchase(body: PurchaseInput, request: Request, db: DbSession, shop_id: ShopId, now: Now) -> PurchasePreviewOut:
    plan = service.plan_purchase(
        db, shop_id, lines=specs(body), total_paise=body.total_paise, paid_paise=body.paid_paise,
        paid_method=body.paid_method, supplier_name=body.supplier_name, purchased_on=body.purchased_on,
        note=body.note, today=today(request, now),
    )
    db.rollback()  # a preview never writes
    return PurchasePreviewOut(
        supplier_name=plan.supplier_name,
        purchased_on=plan.purchased_on,
        total_paise=plan.total_paise,
        paid_paise=plan.paid_paise,
        paid_method=plan.paid_method,
        payment_status=plan.payment_status,  # type: ignore[arg-type]
        outstanding_paise=plan.outstanding_paise,
        note=plan.note,
        lines=[line_preview(x) for x in plan.lines],
    )


@router.post("/purchases", response_model=PurchaseResultOut, status_code=201)
def record_purchase(
    body: PurchaseCommit, request: Request, response: Response, db: DbSession, shop_id: ShopId, now: Now
) -> PurchaseResultOut:
    result = service.record_purchase(
        db, shop_id, lines=specs(body), total_paise=body.total_paise, paid_paise=body.paid_paise,
        paid_method=body.paid_method, supplier_name=body.supplier_name, purchased_on=body.purchased_on,
        note=body.note, idempotency_key=body.idempotency_key, now=now, today=today(request, now),
    )
    response.status_code = 200 if result.replayed else 201
    return PurchaseResultOut(purchase=purchase_out(db, shop_id, result.purchase), replayed=result.replayed)


@router.get("/purchases", response_model=list[PurchaseOut])
def list_purchases(
    db: DbSession,
    shop_id: ShopId,
    limit: int = Query(default=50, ge=1, le=200),
    before_id: DbId | None = Query(default=None, ge=1),
) -> list[PurchaseOut]:
    return [purchase_out(db, shop_id, p) for p in service.list_purchases(db, shop_id, limit=limit, before_id=before_id)]


@router.get("/purchases/{purchase_id}", response_model=PurchaseOut)
def get_purchase(purchase_id: DbId, db: DbSession, shop_id: ShopId) -> PurchaseOut:
    return purchase_out(db, shop_id, service.get_purchase(db, shop_id, purchase_id))


@router.post("/purchases/{purchase_id}/reversal/preview", response_model=PurchaseReversalPreviewOut)
def preview_purchase_reversal(
    purchase_id: DbId, body: PurchaseReversalInput, db: DbSession, shop_id: ShopId
) -> PurchaseReversalPreviewOut:
    plan = service.plan_purchase_reversal(db, shop_id, purchase_id=purchase_id, reason=body.reason)
    original = purchase_out(db, shop_id, plan.original)
    lines = []
    for line in original.lines:
        before_after = plan.stock.get(line.product.id)
        lines.append(
            LinePreviewOut(
                product=line.product, quantity_milli=line.quantity_milli, line_total_paise=line.line_total_paise,
                track_stock=line.movement_id is not None,
                stock_before_milli=before_after[0] if before_after else None,
                stock_after_milli=before_after[1] if before_after else None,
            )
        )  # fmt: skip
    db.rollback()
    return PurchaseReversalPreviewOut(original=original, lines=lines)


@router.post("/purchases/{purchase_id}/reversal", response_model=PurchaseResultOut, status_code=201)
def record_purchase_reversal(
    purchase_id: DbId, body: PurchaseReversalCommit, response: Response, db: DbSession, shop_id: ShopId, now: Now
) -> PurchaseResultOut:
    result = service.record_purchase_reversal(
        db, shop_id, purchase_id=purchase_id, reason=body.reason, idempotency_key=body.idempotency_key, now=now
    )
    response.status_code = 200 if result.replayed else 201
    return PurchaseResultOut(purchase=purchase_out(db, shop_id, result.purchase), replayed=result.replayed)
