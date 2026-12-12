from datetime import date, datetime

from fastapi import APIRouter, Query, Request, Response

from app.core.clock import Now
from app.core.db import DbSession
from app.core.limits import DbId
from app.modules.expenses import service
from app.modules.expenses.models import Expense
from app.modules.expenses.schemas import (
    ExpenseCommit,
    ExpenseInput,
    ExpenseOut,
    ExpensePreviewOut,
    ExpenseResultOut,
    ExpenseReversalCommit,
    ExpenseReversalInput,
    ExpenseReversalPreviewOut,
)
from app.modules.reports.service import business_date
from app.modules.shops.deps import ShopId

router = APIRouter(tags=["expenses"])


def today(request: Request, now: datetime) -> date:
    return business_date(now, request.app.state.settings.business_timezone)


def expense_out(db: DbSession, shop_id: int, expense: Expense) -> ExpenseOut:
    return ExpenseOut(
        id=expense.id,
        kind=expense.kind,  # type: ignore[arg-type]
        category=expense.category,  # type: ignore[arg-type]
        amount_paise=expense.amount_paise,
        paid_method=expense.paid_method,  # type: ignore[arg-type]
        spent_on=expense.spent_on,
        note=expense.note,
        reverses_id=expense.reverses_id,
        reversed_by_id=service.reversal_ids_for(db, shop_id, [expense.id]).get(expense.id),
        reason=expense.reason,
        created_at=expense.created_at,
    )


@router.post("/expenses/preview", response_model=ExpensePreviewOut)
def preview_expense(body: ExpenseInput, request: Request, db: DbSession, shop_id: ShopId, now: Now) -> ExpensePreviewOut:
    plan = service.plan_expense(
        category=body.category, amount_paise=body.amount_paise, paid_method=body.paid_method,
        spent_on=body.spent_on, note=body.note, today=today(request, now),
    )  # fmt: skip
    db.rollback()  # a preview never writes
    return ExpensePreviewOut(
        category=plan.category,  # type: ignore[arg-type]
        amount_paise=plan.amount_paise,
        paid_method=plan.paid_method,  # type: ignore[arg-type]
        spent_on=plan.spent_on,
        note=plan.note,
    )


@router.post("/expenses", response_model=ExpenseResultOut, status_code=201)
def record_expense(
    body: ExpenseCommit, request: Request, response: Response, db: DbSession, shop_id: ShopId, now: Now
) -> ExpenseResultOut:
    result = service.record_expense(
        db, shop_id, category=body.category, amount_paise=body.amount_paise, paid_method=body.paid_method,
        spent_on=body.spent_on, note=body.note, idempotency_key=body.idempotency_key, now=now,
        today=today(request, now),
    )  # fmt: skip
    response.status_code = 200 if result.replayed else 201
    return ExpenseResultOut(expense=expense_out(db, shop_id, result.expense), replayed=result.replayed)


@router.get("/expenses", response_model=list[ExpenseOut])
def list_expenses(
    db: DbSession,
    shop_id: ShopId,
    limit: int = Query(default=50, ge=1, le=200),
    before_id: DbId | None = Query(default=None, ge=1),
) -> list[ExpenseOut]:
    return [expense_out(db, shop_id, e) for e in service.list_expenses(db, shop_id, limit=limit, before_id=before_id)]


@router.get("/expenses/{expense_id}", response_model=ExpenseOut)
def get_expense(expense_id: DbId, db: DbSession, shop_id: ShopId) -> ExpenseOut:
    return expense_out(db, shop_id, service.get_expense(db, shop_id, expense_id))


@router.post("/expenses/{expense_id}/reversal/preview", response_model=ExpenseReversalPreviewOut)
def preview_expense_reversal(
    expense_id: DbId, body: ExpenseReversalInput, db: DbSession, shop_id: ShopId
) -> ExpenseReversalPreviewOut:
    original, reason = service.plan_expense_reversal(db, shop_id, expense_id=expense_id, reason=body.reason)
    out = ExpenseReversalPreviewOut(original=expense_out(db, shop_id, original), reason=reason)
    db.rollback()
    return out


@router.post("/expenses/{expense_id}/reversal", response_model=ExpenseResultOut, status_code=201)
def record_expense_reversal(
    expense_id: DbId, body: ExpenseReversalCommit, response: Response, db: DbSession, shop_id: ShopId, now: Now
) -> ExpenseResultOut:
    result = service.record_expense_reversal(
        db, shop_id, expense_id=expense_id, reason=body.reason, idempotency_key=body.idempotency_key, now=now
    )
    response.status_code = 200 if result.replayed else 201
    return ExpenseResultOut(expense=expense_out(db, shop_id, result.expense), replayed=result.replayed)
