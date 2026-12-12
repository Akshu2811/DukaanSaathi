"""Pending actions: create, confirm, cancel, expire.

Confirmation follows the approved atomic design. It runs inside the caller's single database
transaction (every SQLite transaction here starts with BEGIN IMMEDIATE):
1. read the action; confirmed → replay, other non-pending → report, expired → expire;
2. ledger.record_* with the action's idempotency key and commit=False (insert + flush);
3. ONE conditional UPDATE sets status='confirmed' AND transaction_id together, only if the
   action is still pending and unexpired, so the database rule
   "confirmed <=> transaction_id IS NOT NULL" holds after every statement;
4. the caller updates the conversation and commits once.
Any failure rolls back the ledger row and the action change together. The caller re-reads,
so a request that lost a race returns the winner's transaction id.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Literal

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, DomainError, NotFoundError
from app.modules.assistant.models import PendingAction
from app.modules.ledger import service as ledger
from app.modules.ledger.models import LedgerTransaction


class RetryTurn(Exception):
    """Another request changed the action first. Roll back and handle the turn again."""


class ConfirmValidationFailed(Exception):
    """The ledger rejected the action at confirmation time (rolled back by the caller)."""

    def __init__(self, action_id: int, error: DomainError) -> None:
        super().__init__(error.code)
        self.action_id = action_id
        self.error = error


@dataclass
class ConfirmOutcome:
    status: Literal["saved", "replayed", "expired", "not_pending"]
    action: PendingAction
    transaction: LedgerTransaction | None = None
    balance_paise: int | None = None


def get_action(db: Session, shop_id: int, action_id: int) -> PendingAction:
    action = db.scalar(
        select(PendingAction).where(PendingAction.id == action_id, PendingAction.shop_id == shop_id)
    )
    if action is None:
        raise NotFoundError("ACTION_NOT_FOUND", f"Pending action {action_id} was not found.")
    return action


def create(
    db: Session,
    *,
    shop_id: int,
    conversation_id: int,
    kind: str,
    payload: dict[str, Any],
    preview: dict[str, Any],
    evidence: dict[str, Any],
    now: datetime,
    ttl_seconds: int,
) -> PendingAction:
    # The previous live action is superseded first, so the "one live action per
    # conversation" index is satisfied when the new one is inserted.
    supersede_live(db, conversation_id=conversation_id, now=now)
    action = PendingAction(
        shop_id=shop_id,
        conversation_id=conversation_id,
        kind=kind,
        status="pending",
        payload=payload,
        preview=preview,
        evidence=evidence,
        idempotency_key=f"asst-{uuid.uuid4().hex}",
        transaction_id=None,
        expires_at=now + timedelta(seconds=ttl_seconds),
        created_at=now,
    )
    db.add(action)
    db.flush()
    return action


def supersede_live(db: Session, *, conversation_id: int, now: datetime) -> int:
    result = db.execute(
        update(PendingAction)
        .where(PendingAction.conversation_id == conversation_id, PendingAction.status == "pending")
        .values(status="superseded", resolved_at=now)
        .execution_options(synchronize_session=False)
    )
    return int(result.rowcount)


def _transition(db: Session, action_id: int, status: str, now: datetime, **extra: Any) -> bool:
    result = db.execute(
        update(PendingAction)
        .where(PendingAction.id == action_id, PendingAction.status == "pending")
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


def _replay(db: Session, shop_id: int, action: PendingAction) -> ConfirmOutcome:
    assert action.transaction_id is not None
    tx = ledger.get_transaction(db, shop_id, action.transaction_id)
    balance = ledger.customer_balance(db, shop_id, tx.customer_id) if tx.customer_id else None
    return ConfirmOutcome("replayed", action, tx, balance)


def confirm(db: Session, shop_id: int, action_id: int, now: datetime) -> ConfirmOutcome:
    action = get_action(db, shop_id, action_id)
    db.refresh(action)  # the identity map must not hide another request's committed change
    if action.status == "confirmed":
        return _replay(db, shop_id, action)
    if action.status != "pending":
        return ConfirmOutcome("not_pending", action)
    if action.expires_at <= now:
        expire(db, action.id, now)
        return ConfirmOutcome("expired", action)

    record = {"sale": ledger.record_sale, "repayment": ledger.record_repayment}.get(action.kind)
    if record is None:
        raise DomainError("ACTION_KIND_UNSUPPORTED", f"Cannot confirm a {action.kind}.")
    payload = dict(action.payload)
    if action.kind == "repayment" and "method" not in payload:
        # Only a preview stored before UPI existed (2U) lacks the method in its payload. Use the
        # method that preview showed the shopkeeper when they confirmed it; if it showed none,
        # the ledger refuses (INVALID_PAYMENT_METHOD). Never filled in as cash (QA D-01).
        payload["method"] = (action.preview or {}).get("method")
    try:
        result = record(
            db,
            shop_id,
            **payload,
            idempotency_key=action.idempotency_key,
            now=now,
            commit=False,
        )
    except DomainError as exc:
        if exc.code in {"TRANSACTION_CONFLICT", "IDEMPOTENCY_KEY_REUSED"}:
            raise RetryTurn from exc
        raise ConfirmValidationFailed(action.id, exc) from exc
    except IntegrityError as exc:
        raise RetryTurn from exc

    claimed = db.execute(
        update(PendingAction)
        .where(
            PendingAction.id == action.id,
            PendingAction.status == "pending",
            PendingAction.expires_at > now,
        )
        .values(status="confirmed", transaction_id=result.transaction.id, resolved_at=now)
        .execution_options(synchronize_session=False)
    )
    if claimed.rowcount != 1:
        raise RetryTurn
    return ConfirmOutcome("saved", action, result.transaction, result.customer_balance_paise)


def not_pending_error(action: PendingAction) -> ConflictError:
    status = action.status.upper()
    messages = {
        "CANCELLED": "This sale was cancelled. Nothing was saved.",
        "SUPERSEDED": "This preview was replaced by a newer one. Nothing was saved from it.",
        "EXPIRED": "This preview expired. Nothing was saved.",
        "FAILED": "This preview could not be saved.",
        "CONFIRMED": "This sale was already saved.",
    }
    return ConflictError(
        f"ACTION_{status}",
        messages.get(status, "This action can no longer be confirmed."),
        details={"action_id": action.id, "status": action.status},
    )
