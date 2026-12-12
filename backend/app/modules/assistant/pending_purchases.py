"""Pending purchases (Round 3 Module 2): create, confirm, cancel, expire.

The same atomic protocol as Round 2's `pending.py`, against the separate `pending_purchases`
table (the Round 2 `pending_actions` table is unchanged). It runs inside the caller's single turn
transaction, which starts with BEGIN IMMEDIATE:
1. read the action; confirmed -> replay, other non-pending -> report, expired -> expire;
2. purchases.record_purchase with the action's idempotency key and commit=False;
3. ONE conditional UPDATE sets status='confirmed' AND purchase_id together, only if the action is
   still pending and unexpired, so "confirmed <=> purchase_id IS NOT NULL" always holds;
4. the caller updates the conversation and commits once.
Any failure rolls back the purchase and the action change together.

One open preview per conversation, across all pending tables: `create` first supersedes a live
sale or repayment preview (pending.supersede_live), a live expense preview (Module 3) and a live
purchase preview. Round 2 code that creates
or supersedes a sale or repayment preview calls `supersede_live` here too.
"""

import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any, Literal

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, DomainError, NotFoundError
from app.modules.assistant import pending, pending_expenses
from app.modules.assistant.models import PendingPurchase
from app.modules.inventory.lines import LineSpec
from app.modules.purchases import service as purchases
from app.modules.purchases.models import Purchase

_P = PendingPurchase


class PurchaseConfirmFailed(Exception):
    """The purchase was rejected at confirmation time (rolled back by the caller)."""

    def __init__(self, action_id: int, error: DomainError) -> None:
        super().__init__(error.code)
        self.action_id = action_id
        self.error = error


@dataclass
class PurchaseOutcome:
    status: Literal["saved", "replayed", "expired", "not_pending"]
    action: PendingPurchase
    purchase: Purchase | None = None


def get_action(db: Session, shop_id: int, action_id: int) -> PendingPurchase:
    action = db.scalar(select(_P).where(_P.id == action_id, _P.shop_id == shop_id))
    if action is None:
        raise NotFoundError("ACTION_NOT_FOUND", f"Pending purchase {action_id} was not found.")
    return action


def supersede_live(db: Session, *, conversation_id: int, now: datetime) -> int:
    result = db.execute(
        update(_P)
        .where(_P.conversation_id == conversation_id, _P.status == "pending")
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
) -> PendingPurchase:
    # One open preview per conversation, across all three tables (expenses: Module 3).
    pending.supersede_live(db, conversation_id=conversation_id, now=now)
    pending_expenses.supersede_live(db, conversation_id=conversation_id, now=now)
    supersede_live(db, conversation_id=conversation_id, now=now)
    action = PendingPurchase(
        shop_id=shop_id,
        conversation_id=conversation_id,
        status="pending",
        payload=payload,
        preview=preview,
        idempotency_key=f"asst-p-{uuid.uuid4().hex}",
        purchase_id=None,
        expires_at=now + timedelta(seconds=ttl_seconds),
        created_at=now,
    )
    db.add(action)
    db.flush()
    return action


def _transition(db: Session, action_id: int, status: str, now: datetime, **extra: Any) -> bool:
    result = db.execute(
        update(_P)
        .where(_P.id == action_id, _P.status == "pending")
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


def record_kwargs(payload: dict[str, Any]) -> dict[str, Any]:
    """The stored payload (JSON) as keyword arguments for purchases.record_purchase."""
    return {
        **payload,
        "lines": [LineSpec(**x) for x in payload["lines"]],
        "purchased_on": date.fromisoformat(payload["purchased_on"]) if payload.get("purchased_on") else None,
    }


def confirm(db: Session, shop_id: int, action_id: int, now: datetime, today: date) -> PurchaseOutcome:
    action = get_action(db, shop_id, action_id)
    db.refresh(action)  # the identity map must not hide another request's committed change
    if action.status == "confirmed":
        assert action.purchase_id is not None
        return PurchaseOutcome("replayed", action, purchases.get_purchase(db, shop_id, action.purchase_id))
    if action.status != "pending":
        return PurchaseOutcome("not_pending", action)
    if action.expires_at <= now:
        expire(db, action.id, now)
        return PurchaseOutcome("expired", action)
    try:
        result = purchases.record_purchase(
            db,
            shop_id,
            **record_kwargs(action.payload),
            idempotency_key=action.idempotency_key,
            now=now,
            today=today,
            commit=False,
        )
    except DomainError as exc:
        if exc.code in {"WRITE_CONFLICT", "IDEMPOTENCY_KEY_REUSED"}:
            raise pending.RetryTurn from exc
        raise PurchaseConfirmFailed(action.id, exc) from exc
    except IntegrityError as exc:
        raise pending.RetryTurn from exc

    claimed = db.execute(
        update(_P)
        .where(_P.id == action.id, _P.status == "pending", _P.expires_at > now)
        .values(status="confirmed", purchase_id=result.purchase.id, resolved_at=now)
        .execution_options(synchronize_session=False)
    )
    if claimed.rowcount != 1:
        raise pending.RetryTurn
    return PurchaseOutcome("saved", action, result.purchase)


def not_pending_error(action: PendingPurchase) -> ConflictError:
    status = action.status.upper()
    messages = {
        "CANCELLED": "This purchase was cancelled. Nothing was saved.",
        "SUPERSEDED": "This preview was replaced by a newer one. Nothing was saved from it.",
        "EXPIRED": "This preview expired. Nothing was saved.",
        "FAILED": "This purchase could not be saved.",
        "CONFIRMED": "This purchase was already saved.",
    }
    return ConflictError(
        f"ACTION_{status}",
        messages.get(status, "This purchase can no longer be confirmed."),
        details={"action_id": action.id, "status": action.status},
    )
