"""Expenses: plan (validate, write nothing), then record the expense and its audit row in one
transaction (BEGIN IMMEDIATE). A retried confirmation with the same idempotency key returns the
original expense; the same key for a different expense is a 409. A correction is a reversal row.

Rules:
- The amount is a positive integer number of paise (at most ₹1 crore, like every amount).
- The method (cash or UPI) is required: an expense is money already paid out, and the method
  is never assumed. UPI is what the shopkeeper declared; it is never verified.
- The category is one of CATEGORIES; the date defaults to today in the business timezone and is
  never in the future.
"""

from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, DomainError, NotFoundError
from app.core.idempotency import commit_or_conflict, find_replay
from app.modules.audit import service as audit
from app.modules.expenses.models import CATEGORIES, Expense

_E = Expense


def _clean(text: str | None) -> str | None:
    if text is None:
        return None
    cleaned = " ".join(text.split())
    return cleaned or None


@dataclass(frozen=True)
class ExpensePlan:
    category: str
    amount_paise: int
    paid_method: str
    spent_on: date
    note: str | None


def plan_expense(
    *,
    category: str,
    amount_paise: int,
    paid_method: str | None,
    spent_on: date | None,
    note: str | None,
    today: date,
) -> ExpensePlan:
    if category not in CATEGORIES:
        raise DomainError(
            "EXPENSE_CATEGORY_UNKNOWN", "Choose one of the expense categories.", details={"categories": list(CATEGORIES)}
        )
    if amount_paise <= 0:
        raise DomainError("INVALID_AMOUNT", "The expense amount must be more than zero.")
    if paid_method not in ("cash", "upi"):
        raise DomainError("PAYMENT_METHOD_REQUIRED", "Say whether the expense was paid in cash or by UPI.")
    day = spent_on or today
    if day > today:
        raise DomainError(
            "EXPENSE_DATE_IN_FUTURE",
            "An expense date cannot be in the future.",
            details={"spent_on": day.isoformat(), "today": today.isoformat()},
        )
    return ExpensePlan(category, amount_paise, paid_method, day, _clean(note))


@dataclass(frozen=True)
class ExpenseResult:
    expense: Expense
    replayed: bool


def record_expense(
    db: Session,
    shop_id: int,
    *,
    category: str,
    amount_paise: int,
    paid_method: str | None,
    spent_on: date | None,
    note: str | None,
    idempotency_key: str,
    now: datetime,
    today: date,
    commit: bool = True,
) -> ExpenseResult:
    clean_note = _clean(note)

    def same(e: Expense) -> bool:
        return (
            e.kind == "expense"
            and e.category == category
            and e.amount_paise == amount_paise
            and e.paid_method == paid_method
            and e.note == clean_note
            and (spent_on is None or e.spent_on == spent_on)
        )

    replay = find_replay(db, Expense, shop_id, idempotency_key, same)
    if replay is not None:
        return ExpenseResult(replay, replayed=True)
    plan = plan_expense(
        category=category, amount_paise=amount_paise, paid_method=paid_method, spent_on=spent_on, note=note, today=today
    )
    expense = Expense(
        shop_id=shop_id,
        kind="expense",
        category=plan.category,
        amount_paise=plan.amount_paise,
        paid_method=plan.paid_method,
        spent_on=plan.spent_on,
        note=plan.note,
        idempotency_key=idempotency_key,
        created_at=now,
    )
    db.add(expense)
    db.flush()
    audit.record(
        db, shop_id=shop_id, action="expense.recorded", entity_type="expense", entity_id=expense.id, now=now,
        after={"category": plan.category, "amount_paise": plan.amount_paise, "paid_method": plan.paid_method,
               "spent_on": plan.spent_on.isoformat()},
    )  # fmt: skip
    if commit:
        commit_or_conflict(db)
    return ExpenseResult(expense, replayed=False)


# --- Reads ---------------------------------------------------------------------------------


def get_expense(db: Session, shop_id: int, expense_id: int) -> Expense:
    expense = db.scalar(select(_E).where(_E.id == expense_id, _E.shop_id == shop_id))
    if expense is None:
        raise NotFoundError("EXPENSE_NOT_FOUND", f"Expense {expense_id} was not found.")
    return expense


def reversal_ids_for(db: Session, shop_id: int, ids: list[int]) -> dict[int, int]:
    if not ids:
        return {}
    rows = db.execute(select(_E.reverses_id, _E.id).where(_E.shop_id == shop_id, _E.reverses_id.in_(ids)))
    return {original: rev for original, rev in rows}


def list_expenses(db: Session, shop_id: int, *, limit: int, before_id: int | None = None) -> list[Expense]:
    stmt = select(_E).where(_E.shop_id == shop_id)
    if before_id is not None:
        stmt = stmt.where(_E.id < before_id)
    return list(db.scalars(stmt.order_by(_E.id.desc()).limit(limit)))


# --- Reversals -----------------------------------------------------------------------------


def plan_expense_reversal(db: Session, shop_id: int, *, expense_id: int, reason: str) -> tuple[Expense, str]:
    original = get_expense(db, shop_id, expense_id)
    if original.kind == "reversal":
        raise DomainError("CANNOT_REVERSE_REVERSAL", "A reversal cannot itself be reversed.")
    existing = reversal_ids_for(db, shop_id, [original.id]).get(original.id)
    if existing is not None:
        raise ConflictError(
            "ALREADY_REVERSED", f"Expense {original.id} has already been reversed.", details={"reversal_id": existing}
        )
    clean = _clean(reason)
    if clean is None:
        raise DomainError("REVERSAL_REASON_REQUIRED", "A reason is required for a reversal.")
    return original, clean


def record_expense_reversal(
    db: Session, shop_id: int, *, expense_id: int, reason: str, idempotency_key: str, now: datetime
) -> ExpenseResult:
    replay = find_replay(
        db, Expense, shop_id, idempotency_key, lambda e: e.kind == "reversal" and e.reverses_id == expense_id
    )
    if replay is not None:
        return ExpenseResult(replay, replayed=True)
    original, clean = plan_expense_reversal(db, shop_id, expense_id=expense_id, reason=reason)
    reversal = Expense(
        shop_id=shop_id,
        kind="reversal",
        category=original.category,
        amount_paise=-original.amount_paise,
        paid_method=original.paid_method,
        spent_on=original.spent_on,
        reverses_id=original.id,
        reason=clean,
        idempotency_key=idempotency_key,
        created_at=now,
    )
    db.add(reversal)
    db.flush()
    audit.record(
        db, shop_id=shop_id, action="expense.reversed", entity_type="expense", entity_id=original.id, now=now,
        after={"reversal_id": reversal.id, "reason": clean},
    )  # fmt: skip
    commit_or_conflict(db)
    return ExpenseResult(reversal, replayed=False)
