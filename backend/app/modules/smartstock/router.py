"""SmartStock API (Day 2, Phase 2): GET only, scoped to the signed-in session's shop."""

from fastapi import APIRouter, Request

from app.core.clock import Now
from app.core.db import DbSession
from app.core.limits import DbId
from app.modules.shops.deps import ShopId
from app.modules.smartstock import service
from app.modules.smartstock.schemas import OverviewOut, ProductIntelOut

router = APIRouter(tags=["smartstock"])


@router.get("/smartstock/overview", response_model=OverviewOut)
def smartstock_overview(request: Request, db: DbSession, shop_id: ShopId, now: Now) -> dict:
    """Every active stock-tracked product: stock status, average daily sales, stockout estimate
    and reorder recommendation, with a summary. Read-only."""
    try:
        return service.overview(db, shop_id, now, request.app.state.settings.business_timezone)
    finally:
        db.rollback()  # read-only: release the transaction


@router.get("/smartstock/products/{product_id}", response_model=ProductIntelOut)
def smartstock_product(product_id: DbId, request: Request, db: DbSession, shop_id: ShopId, now: Now) -> dict:
    """One product's stock intelligence (the same entry as in the overview). 404 for a product of
    another shop; 409 SMARTSTOCK_NOT_ELIGIBLE for an inactive or untracked product."""
    try:
        return service.product_detail(db, shop_id, product_id, now, request.app.state.settings.business_timezone)
    finally:
        db.rollback()
