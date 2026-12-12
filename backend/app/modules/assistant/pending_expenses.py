"""Pending expenses (Round 3 Module 3): create, confirm, cancel, expire.

The same atomic protocol as `pending_purchases.py`, against the separate `pending_expenses`
table, inside the caller's single turn transaction (BEGIN IMMEDIATE):
1. read the action; confirmed -> replay, other non-pending -> report, expired -> expire;
2. expenses.record_expense with the action's idempotency key and commit=False;
3. ONE conditional UPDATE sets status='confirmed' AND expense_id together, only if the action is
   still pending and unexpired;
4. the caller updates the conversation and commits once.

One open preview per conversation, across all three tables: `create` first supersedes a live
sale / repayment, purchase and expense preview. `pending_purchases.create` and the dialogue's
sale / repayment hold call `supersede_live` here too.
"""

import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any, Literal

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, DomainError, NotFoundError
from app.modules.assistant import pending
from app.modules.assistant.models import PendingExpense
from app.modules.expenses import service as expenses
from app.modules.expenses.models import Expense

_X = PendingExpense


class ExpenseConfirmFailed(Exception):
    """The expense was rejected at confirmation time (rolled back by the caller)."""

    def __init__(self, action_id: int, error: DomainError) -> None:
        super().__init__(error.code)
        self.action_id = action_id
        self.error = error


@dataclass
class ExpenseOutcome:
    status: Literal["saved", "replayed", "expired", "not_pending"]
    action: PendingExpense
    expense: Expense | None = None


def get_action(db: Session, shop_id: int, action_id: int) -> PendingExpense:
    action = db.scalar(select(_X).where(_X.id == action_id, _X.shop_id == shop_id))
    if action is None:
        raise NotFoundError("ACTION_NOT_FOUND", f"Pending expense {action_id} was not found.")
    return action


def supersede_live(db: Session, *, conversation_id: int, now: datetime) -> int:
    result = db.execute(
        update(_X)
        .where(_X.conversation_id == conversation_id, _X.status == "pending")
        .values(status="superseded", resolved_at=now)
        .execution_options(synchronize_session=False)
    )
    return int(result.rowcount)


def create(
    db: Session,
    *,
    shop_id: int,
    conversation_id: int,
    payload: dict[str, Any],
    preview: dict[str, Any],
    now: datetime,
    ttl_seconds: int,
) -> PendingExpense:
    from app.modules.assistant import pending_purchases  # imported here: it imports this module

    # One open preview per conversation, across all three tables.
    pending.supersede_live(db, conversation_id=conversation_id, now=now)
    pending_purchases.supersede_live(db, conversation_id=conversation_id, now=now)
    supersede_live(db, conversation_id=conversation_id, now=now)
    action = PendingExpense(
        shop_id=shop_id,
        conversation_id=conversation_id,
        status="pending",
        payload=payload,
        preview=preview,
        idempotency_key=f"asst-e-{uuid.uuid4().hex}",
        expense_id=None,
        expires_at=now + timedelta(seconds=ttl_seconds),
        created_at=now,
    )
    db.add(action)
    db.flush()
    return action


def _transition(db: Session, action_id: int, status: str, now: datetime, **extra: Any) -> bool:
    result = db.execute(
        update(_X)
        .where(_X.id == action_id, _X.status == "pending")
        .values(status=status, resolved_at=now, **extra)
        .execution_options(synchronize_session=False)
    )
    return result.rowcount == 1


def cancel(db: Session, action_id: int, now: datetime) -> bool:
    return _transition(db, action_id, "cancelled", now)


def mark_failed(db: Session, action_id: int, code: str, now: datetime) -> bool:
    return _transition(db, action_id, "failed", now, error_code=code)


def expire(db: Session, action_id: int, now: datetime) -> bool:
    return _transition(db, action_id, "expired", now)


def confirm(db: Session, shop_id: int, action_id: int, now: datetime, today: date) -> ExpenseOutcome:
    action = get_action(db, shop_id, action_id)
    db.refresh(action)  # the identity map must not hide another request's committed change
    if action.status == "confirmed":
        assert action.expense_id is not None
        return ExpenseOutcome("replayed", action, expenses.get_expense(db, shop_id, action.expense_id))
    if action.status != "pending":
        return ExpenseOutcome("not_pending", action)
    if action.expires_at <= now:
        expire(db, action.id, now)
        return ExpenseOutcome("expired", action)
    payload = action.payload
    try:
        result = expenses.record_expense(
            db,
            shop_id,
            category=payload["category"],
            amount_paise=payload["amount_paise"],
            paid_method=payload["paid_method"],
            spent_on=date.fromisoformat(payload["spent_on"]),
            note=payload.get("note"),
            idempotency_key=action.idempotency_key,
            now=now,
            today=today,
            commit=False,
        )
    except DomainError as exc:
        if exc.code in {"WRITE_CONFLICT", "IDEMPOTENCY_KEY_REUSED"}:
            raise pending.RetryTurn from exc
        raise ExpenseConfirmFailed(action.id, exc) from exc
    except IntegrityError as exc:
        raise pending.RetryTurn from exc

    claimed = db.execute(
        update(_X)
        .where(_X.id == action.id, _X.status == "pending", _X.expires_at > now)
        .values(status="confirmed", expense_id=result.expense.id, resolved_at=now)
        .execution_options(synchronize_session=False)
    )
    if claimed.rowcount != 1:
        raise pending.RetryTurn
    return ExpenseOutcome("saved", action, result.expense)


def not_pending_error(action: PendingExpense) -> ConflictError:
    status = action.status.upper()
    messages = {
        "CANCELLED": "This expense was cancelled. Nothing was saved.",
        "SUPERSEDED": "This preview was replaced by a newer one. Nothing was saved from it.",
        "EXPIRED": "This preview expired. Nothing was saved.",
        "FAILED": "This expense could not be saved.",
        "CONFIRMED": "This expense was already saved.",
    }
    return ConflictError(
        f"ACTION_{status}",
        messages.get(status, "This expense can no longer be confirmed."),
        details={"action_id": action.id, "status": action.status},
    )
