"""Business Brain API (Day 2, Phase 3): GET only, scoped to the signed-in session's shop."""

from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request

from app.core.clock import Now
from app.core.db import DbSession
from app.core.limits import CalendarDate
from app.modules.business_brain import service
from app.modules.business_brain.schemas import BestSellersReportOut, SummaryOut
from app.modules.reports.service import business_date
from app.modules.shops.deps import ShopId

router = APIRouter(tags=["business-brain"])


def _period_dict(period: service.Period) -> dict:
    out = period.out()
    return {**out, "date_from": out.pop("from"), "date_to": out.pop("to")}


@router.get("/business-brain/summary", response_model=SummaryOut, response_model_by_alias=True)
def business_summary(
    request: Request, db: DbSession, shop_id: ShopId, now: Now,
    period: Literal["day", "week"] = "day",
    day: Annotated[CalendarDate | None, Query(alias="date")] = None,
) -> dict:
    """Sales, money in and out, best sellers, customer outstanding and profit availability for one
    business day or one week (Monday to Sunday, ending today at the latest). Read-only."""
    timezone = request.app.state.settings.business_timezone
    today = business_date(now, timezone)
    try:
        p = service.period_for(period, day or today, today, timezone)
        body = service.summary(db, shop_id, p)
    finally:
        db.rollback()  # read-only: release the transaction
    return {**body, "period": _period_dict(p)}


@router.get("/business-brain/best-sellers", response_model=BestSellersReportOut, response_model_by_alias=True)
def business_best_sellers(
    request: Request, db: DbSession, shop_id: ShopId, now: Now,
    date_from: Annotated[CalendarDate | None, Query(alias="from")] = None,
    date_to: Annotated[CalendarDate | None, Query(alias="to")] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 10,
) -> dict:
    """Products ranked by the value of confirmed, un-reversed sale lines in [from, to]."""
    timezone = request.app.state.settings.business_timezone
    today = business_date(now, timezone)
    end = date_to or today
    try:
        p = service.range_period(date_from or end, end, today, timezone)
        body = service.best_sellers(db, shop_id, p, limit)
    finally:
        db.rollback()
    return {**body, "period": _period_dict(p)}
