"""Monthly Profit & Loss API: GET only, scoped to the signed-in session's shop."""

from typing import Annotated, Any

from fastapi import APIRouter, Query, Request

from app.core.clock import Now
from app.core.db import DbSession
from app.modules.performance import service
from app.modules.reports.service import business_date
from app.modules.shops.deps import ShopId

router = APIRouter(tags=["business-performance"])


@router.get("/business-performance/monthly")
def monthly_performance(
    request: Request, db: DbSession, shop_id: ShopId, now: Now,
    month: Annotated[str | None, Query(pattern=r"^(20\d\d|2100)-(0[1-9]|1[0-2])$")] = None,
    history: Annotated[int, Query(ge=1, le=service.MAX_HISTORY)] = service.DEFAULT_HISTORY,
) -> dict[str, Any]:
    """Sales, cost of the products sold, other shop expenses and profit or loss for one month
    (default: this month), the `history` months before it, and the reasons for the result.
    Read-only; profit is left out when the cost of some sales is unknown."""
    timezone = request.app.state.settings.business_timezone
    today = business_date(now, timezone)
    try:
        return service.monthly_report(db, shop_id, month=month, history=history, today=today, timezone=timezone)
    finally:
        db.rollback()  # read-only: release the transaction
