"""Ledger rules. This module is the only code that writes financial records.

Every write follows the same pattern:
- validate ("plan") without writing,
- write one new row and its audit event (Round 3 Module 4), in the same transaction,
- commit.
A rule violation raises DomainError before anything is written. A replayed request writes
nothing, so it adds no audit event.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, DomainError, NotFoundError
from app.modules.audit import service as audit
from app.modules.customers.models import Customer
from app.modules.inventory.lines import LineSpec, PlannedLine
from app.modules.ledger.models import LedgerTransaction, PaymentMethod, TransactionKind
from app.modules.sales import service as sale_lines

_T = LedgerTransaction


def _clean_note(note: str | None) -> str | None:
    if note is None:
        return None
    text = " ".join(note.split())
    return text or None


def customer_balance(db: Session, shop_id: int, customer_id: int) -> int:
    total = db.scalar(
        select(func.coalesce(func.sum(_T.balance_delta_paise), 0)).where(
            _T.shop_id == shop_id, _T.customer_id == customer_id
        )
    )
    return int(total or 0)


def _active_customer(
    db: Session, shop_id: int, customer_id: int, *, identity_confirmed: bool
) -> Customer:
    # Imported here to avoid a circular import (customers.service reads ledger.models).
    from app.modules.customers.service import full_name_duplicate_ids, get_customer

    customer = get_customer(db, shop_id, customer_id)
    if not customer.is_active:
        raise DomainError(
            "CUSTOMER_INACTIVE",
            f"Customer {customer.code} is inactive.",
            details={"customer_id": customer.id},
        )
    duplicates = full_name_duplicate_ids(db, shop_id, customer)
    if duplicates and not identity_confirmed:
        # Several customers share this full name: block until the shopkeeper verifies
        # that this id (shown with its code and mobile) is the right person.
        raise DomainError(
            "CUSTOMER_VERIFICATION_REQUIRED",
            f"More than one customer is named {customer.full_name}. "
            "Verify this is the right customer before saving.",
            details={"customer_id": customer.id, "duplicate_customer_ids": duplicates},
        )
    return customer


def get_transaction(db: Session, shop_id: int, transaction_id: int) -> LedgerTransaction:
    tx = db.scalar(select(_T).where(_T.shop_id == shop_id, _T.id == transaction_id))
    if tx is None:
        raise NotFoundError(
            "TRANSACTION_NOT_FOUND",
            f"Transaction {transaction_id} was not found.",
            details={"transaction_id": transaction_id},
        )
    return tx


def reversal_ids_for(db: Session, shop_id: int, ids: list[int]) -> dict[int, int]:
    """Map original transaction id -> id of the reversal that undid it."""
    if not ids:
        return {}
    rows = db.execute(
        select(_T.reverses_id, _T.id).where(_T.shop_id == shop_id, _T.reverses_id.in_(ids))
    )
    return {original: reversal for original, reversal in rows if original is not None}


# --- Sales -------------------------------------------------------------------------------


@dataclass(frozen=True)
class SalePlan:
    customer: Customer | None
    total_paise: int
    cash_paise: int
    upi_paise: int
    credit_paise: int
    note: str | None
    balance_before_paise: int | None
    balance_after_paise: int | None
    # Round 3 Module 2: product lines, when the sale names them. Empty for a Round 2 sale.
    lines: tuple[PlannedLine, ...] = ()


def _specs(lines: list[LineSpec] | list[dict] | None) -> list[LineSpec]:
    """Lines from the API (LineSpec) or from a stored assistant payload (plain dicts)."""
    return [x if isinstance(x, LineSpec) else LineSpec(**x) for x in lines or []]


def plan_sale(
    db: Session,
    shop_id: int,
    *,
    customer_id: int | None,
    total_paise: int,
    cash_paise: int,
    credit_paise: int | None = None,
    note: str | None = None,
    identity_confirmed: bool = False,
    upi_paise: int = 0,
    lines: list[LineSpec] | None = None,
) -> SalePlan:
    """Cash + UPI + credit = total. Credit is derived from the others (and cross-checked when
    given). UPI is the amount the shopkeeper declares was paid by UPI; it is not verified."""
    if total_paise <= 0:
        raise DomainError("SALE_TOTAL_NOT_POSITIVE", "Sale total must be greater than zero.")
    if cash_paise < 0:
        raise DomainError("AMOUNT_NEGATIVE", "Cash received cannot be negative.")
    if upi_paise < 0:
        raise DomainError("AMOUNT_NEGATIVE", "UPI received cannot be negative.")
    if cash_paise > total_paise:
        raise DomainError(
            "CASH_EXCEEDS_TOTAL",
            "Cash received cannot be more than the sale total.",
            details={"total_paise": total_paise, "cash_paise": cash_paise},
        )
    if upi_paise > total_paise:
        raise DomainError(
            "UPI_EXCEEDS_TOTAL",
            "UPI received cannot be more than the sale total.",
            details={"total_paise": total_paise, "upi_paise": upi_paise},
        )
    if cash_paise + upi_paise > total_paise:
        raise DomainError(
            "PAID_EXCEEDS_TOTAL",
            "Cash and UPI together cannot be more than the sale total.",
            details={"total_paise": total_paise, "cash_paise": cash_paise, "upi_paise": upi_paise},
        )
    credit = total_paise - cash_paise - upi_paise
    if credit_paise is not None and credit_paise != credit:
        raise DomainError(
            "CREDIT_MISMATCH",
            "Credit must equal the sale total minus cash and UPI received.",
            details={"expected_credit_paise": credit, "credit_paise": credit_paise},
        )

    customer = (
        _active_customer(db, shop_id, customer_id, identity_confirmed=identity_confirmed)
        if customer_id is not None
        else None
    )
    if credit > 0 and customer is None:
        raise DomainError(
            "CREDIT_REQUIRES_CUSTOMER",
            "A sale on credit (udhaar) needs an identified customer.",
            details={"credit_paise": credit},
        )

    planned = tuple(sale_lines.plan(db, shop_id, _specs(lines), total_paise)) if lines else ()
    before = customer_balance(db, shop_id, customer.id) if customer else None
    return SalePlan(
        customer=customer,
        total_paise=total_paise,
        cash_paise=cash_paise,
        upi_paise=upi_paise,
        credit_paise=credit,
        note=_clean_note(note),
        balance_before_paise=before,
        balance_after_paise=None if before is None else before + credit,
        lines=planned,
    )


# --- Repayments --------------------------------------------------------------------------


@dataclass(frozen=True)
class RepaymentPlan:
    customer: Customer
    amount_paise: int
    method: str
    note: str | None
    balance_before_paise: int
    balance_after_paise: int


def plan_repayment(
    db: Session,
    shop_id: int,
    *,
    customer_id: int,
    amount_paise: int,
    note: str | None = None,
    identity_confirmed: bool = False,
    method: str,  # "cash" or "upi", as stated; never defaulted (QA D-01)
) -> RepaymentPlan:
    if method not in (PaymentMethod.CASH, PaymentMethod.UPI):
        raise DomainError(
            "INVALID_PAYMENT_METHOD", "A repayment is either cash or UPI.", details={"method": method}
        )
    if amount_paise <= 0:
        raise DomainError("REPAYMENT_NOT_POSITIVE", "Repayment amount must be greater than zero.")
    customer = _active_customer(db, shop_id, customer_id, identity_confirmed=identity_confirmed)
    balance = customer_balance(db, shop_id, customer.id)
    if balance <= 0:
        raise DomainError(
            "NO_OUTSTANDING_BALANCE",
            f"{customer.full_name} has no outstanding balance.",
            details={
                "balance_paise": balance,
                "amount_paise": amount_paise,
                "customer_name": customer.full_name,
                "customer_code": customer.code,
            },
        )
    if amount_paise > balance:
        # Never silently accepted. Advance payments will get their own confirmed workflow.
        raise DomainError(
            "REPAYMENT_EXCEEDS_BALANCE",
            f"The repayment is more than {customer.full_name}'s outstanding balance.",
            details={
                "balance_paise": balance,
                "amount_paise": amount_paise,
                "excess_paise": amount_paise - balance,
            },
        )
    return RepaymentPlan(
        customer=customer,
        amount_paise=amount_paise,
        method=str(method),
        note=_clean_note(note),
        balance_before_paise=balance,
        balance_after_paise=balance - amount_paise,
    )


# --- Reversals ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ReversalPlan:
    original: LedgerTransaction
    reason: str
    balance_before_paise: int | None
    balance_after_paise: int | None


def plan_reversal(db: Session, shop_id: int, *, transaction_id: int, reason: str) -> ReversalPlan:
    original = get_transaction(db, shop_id, transaction_id)
    if original.kind == TransactionKind.REVERSAL:
        raise DomainError(
            "CANNOT_REVERSE_REVERSAL",
            "A reversal cannot itself be reversed. Record a new transaction instead.",
        )
    existing = reversal_ids_for(db, shop_id, [original.id]).get(original.id)
    if existing is not None:
        raise ConflictError(
            "ALREADY_REVERSED",
            f"Transaction {original.id} has already been reversed.",
            details={"reversal_id": existing},
        )
    clean_reason = _clean_note(reason)
    if clean_reason is None:
        raise DomainError("REVERSAL_REASON_REQUIRED", "A reason is required for a reversal.")

    before = after = None
    if original.customer_id is not None:
        before = customer_balance(db, shop_id, original.customer_id)
        after = before - original.balance_delta_paise
        if after < 0:
            # For example, reversing a sale that has already been repaid. That would create an
            # advance, which isn't supported yet. The repayment must be reversed first.
            raise DomainError(
                "REVERSAL_WOULD_CREATE_ADVANCE",
                "Reversing this would leave the customer with a negative balance. "
                "Reverse the later repayment first.",
                details={"balance_paise": before, "balance_after_paise": after},
            )
    return ReversalPlan(
        original=original,
        reason=clean_reason,
        balance_before_paise=before,
        balance_after_paise=after,
    )


# --- Writes ------------------------------------------------------------------------------


@dataclass(frozen=True)
class RecordResult:
    transaction: LedgerTransaction
    customer_balance_paise: int | None
    replayed: bool


def _find_replay(
    db: Session,
    shop_id: int,
    idempotency_key: str,
    same_request: Callable[[LedgerTransaction], bool],
) -> LedgerTransaction | None:
    existing = db.scalar(
        select(_T).where(_T.shop_id == shop_id, _T.idempotency_key == idempotency_key)
    )
    if existing is None:
        return None
    if not same_request(existing):
        raise ConflictError(
            "IDEMPOTENCY_KEY_REUSED",
            "This confirmation key was already used for a different transaction.",
            details={"transaction_id": existing.id},
        )
    return existing


def _replayed(db: Session, shop_id: int, tx: LedgerTransaction) -> RecordResult:
    balance = customer_balance(db, shop_id, tx.customer_id) if tx.customer_id else None
    return RecordResult(tx, balance, replayed=True)


_AUDIT_ACTION = {
    TransactionKind.SALE: "ledger.sale_recorded",
    TransactionKind.REPAYMENT: "ledger.repayment_recorded",
    TransactionKind.REVERSAL: "ledger.reversal_recorded",
}


def _audit(db: Session, tx: LedgerTransaction, now: datetime) -> None:
    """The audit event for a new ledger row, in the same transaction (Round 3 Module 4).
    Holds the row's money fields as saved; never a secret."""
    fields = {
        "customer_id": tx.customer_id,
        "total_paise": tx.total_paise,
        "cash_paise": tx.cash_paise,
        "upi_paise": tx.upi_paise,
        "credit_paise": tx.credit_paise,
        "repayment_paise": tx.repayment_paise,
        "repayment_method": tx.repayment_method,
        "balance_delta_paise": tx.balance_delta_paise,
        "reverses_id": tx.reverses_id,
        "reason": tx.reason,
    }
    after = {k: v for k, v in fields.items() if v not in (None, 0)} | {"kind": str(tx.kind)}
    audit.record(db, shop_id=tx.shop_id, action=_AUDIT_ACTION[TransactionKind(tx.kind)], entity_type="transaction",
                 entity_id=tx.id, now=now, after=after)


def _flush(db: Session, *, commit: bool) -> None:
    """Flush for the new row's id, mapping a conflict exactly as `_finish` does."""
    if not commit:
        db.flush()
        return
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(
            "TRANSACTION_CONFLICT",
            "The transaction conflicts with one saved at the same time. Please check and retry.",
        ) from exc


def _insert(db: Session, tx: LedgerTransaction, *, now: datetime, commit: bool = True) -> None:
    db.add(tx)
    _flush(db, commit=commit)
    _audit(db, tx, now)
    _finish(db, commit=commit)


def _finish(db: Session, *, commit: bool) -> None:
    if not commit:
        # The caller owns the database transaction (for example, confirming an assistant
        # pending action atomically). Flush to get the id; an IntegrityError propagates so the
        # caller can roll back everything it did in the same transaction.
        db.flush()
        return
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(
            "TRANSACTION_CONFLICT",
            "The transaction conflicts with one saved at the same time. Please check and retry.",
        ) from exc


def record_sale(
    db: Session,
    shop_id: int,
    *,
    customer_id: int | None,
    total_paise: int,
    cash_paise: int,
    credit_paise: int | None,
    note: str | None,
    idempotency_key: str,
    now: datetime,
    identity_confirmed: bool = False,
    commit: bool = True,
    upi_paise: int = 0,
    lines: list[LineSpec] | None = None,
) -> RecordResult:
    clean = _clean_note(note)
    replay = _find_replay(
        db,
        shop_id,
        idempotency_key,
        lambda t: t.kind == TransactionKind.SALE
        and t.customer_id == customer_id
        and t.total_paise == total_paise
        and t.cash_paise == cash_paise
        and t.upi_paise == upi_paise
        and t.note == clean
        and sale_lines.line_key(sale_lines.lines_of(db, shop_id, t.id)) == sale_lines.line_key(_specs(lines)),
    )
    if replay is not None:
        return _replayed(db, shop_id, replay)

    plan = plan_sale(
        db,
        shop_id,
        customer_id=customer_id,
        total_paise=total_paise,
        cash_paise=cash_paise,
        credit_paise=credit_paise,
        note=note,
        identity_confirmed=identity_confirmed,
        upi_paise=upi_paise,
        lines=lines,
    )
    tx = LedgerTransaction(
        shop_id=shop_id,
        customer=plan.customer,
        kind=TransactionKind.SALE,
        total_paise=plan.total_paise,
        cash_paise=plan.cash_paise,
        upi_paise=plan.upi_paise,
        credit_paise=plan.credit_paise,
        repayment_paise=0,
        balance_delta_paise=plan.credit_paise,
        note=plan.note,
        idempotency_key=idempotency_key,
        occurred_at=now,
        created_at=now,
    )
    if not plan.lines:
        _insert(db, tx, now=now, commit=commit)  # a Round 2 sale (now audited)
        return RecordResult(tx, plan.balance_after_paise, replayed=False)
    db.add(tx)
    _flush(db, commit=commit)
    sale_lines.write(db, shop_id, tx.id, list(plan.lines), now=now)
    _audit(db, tx, now)
    _finish(db, commit=commit)
    return RecordResult(tx, plan.balance_after_paise, replayed=False)


def record_repayment(
    db: Session,
    shop_id: int,
    *,
    customer_id: int,
    amount_paise: int,
    note: str | None,
    idempotency_key: str,
    now: datetime,
    identity_confirmed: bool = False,
    commit: bool = True,
    method: str,  # "cash" or "upi", as stated; never defaulted (QA D-01)
) -> RecordResult:
    clean = _clean_note(note)
    replay = _find_replay(
        db,
        shop_id,
        idempotency_key,
        lambda t: t.kind == TransactionKind.REPAYMENT
        and t.customer_id == customer_id
        and t.repayment_paise == amount_paise
        and t.repayment_method == method
        and t.note == clean,
    )
    if replay is not None:
        return _replayed(db, shop_id, replay)

    plan = plan_repayment(
        db,
        shop_id,
        customer_id=customer_id,
        amount_paise=amount_paise,
        note=note,
        identity_confirmed=identity_confirmed,
        method=method,
    )
    tx = LedgerTransaction(
        shop_id=shop_id,
        customer=plan.customer,
        kind=TransactionKind.REPAYMENT,
        total_paise=0,
        cash_paise=0,
        upi_paise=0,
        credit_paise=0,
        repayment_paise=plan.amount_paise,
        repayment_method=plan.method,
        balance_delta_paise=-plan.amount_paise,
        note=plan.note,
        idempotency_key=idempotency_key,
        occurred_at=now,
        created_at=now,
    )
    _insert(db, tx, now=now, commit=commit)
    return RecordResult(tx, plan.balance_after_paise, replayed=False)


def record_reversal(
    db: Session,
    shop_id: int,
    *,
    transaction_id: int,
    reason: str,
    idempotency_key: str,
    now: datetime,
    commit: bool = True,
) -> RecordResult:
    replay = _find_replay(
        db,
        shop_id,
        idempotency_key,
        lambda t: t.kind == TransactionKind.REVERSAL and t.reverses_id == transaction_id,
    )
    if replay is not None:
        return _replayed(db, shop_id, replay)

    plan = plan_reversal(db, shop_id, transaction_id=transaction_id, reason=reason)
    original = plan.original
    tx = LedgerTransaction(
        shop_id=shop_id,
        customer=original.customer,
        kind=TransactionKind.REVERSAL,
        total_paise=-original.total_paise,
        cash_paise=-original.cash_paise,
        upi_paise=-original.upi_paise,
        credit_paise=-original.credit_paise,
        repayment_paise=-original.repayment_paise,
        # A repayment's reversal keeps its method, so cash and UPI reports net out correctly.
        repayment_method=original.repayment_method,
        balance_delta_paise=-original.balance_delta_paise,
        reverses_id=original.id,
        reason=plan.reason,
        idempotency_key=idempotency_key,
        occurred_at=now,
        created_at=now,
    )
    if original.kind != TransactionKind.SALE:
        _insert(db, tx, now=now, commit=commit)
        return RecordResult(tx, plan.balance_after_paise, replayed=False)
    db.add(tx)
    _flush(db, commit=commit)
    # Round 3 Module 2: a sale with product lines gets its stock back (no-op for a Round 2 sale).
    sale_lines.restore_stock(db, shop_id, original.id, tx.id, reason=plan.reason, now=now)
    _audit(db, tx, now)
    _finish(db, commit=commit)
    return RecordResult(tx, plan.balance_after_paise, replayed=False)


# --- Reads -------------------------------------------------------------------------------


def list_transactions(
    db: Session,
    shop_id: int,
    *,
    customer_id: int | None = None,
    kind: TransactionKind | None = None,
    before_id: int | None = None,
    limit: int = 50,
) -> list[LedgerTransaction]:
    stmt = select(_T).where(_T.shop_id == shop_id)
    if customer_id is not None:
        stmt = stmt.where(_T.customer_id == customer_id)
    if kind is not None:
        stmt = stmt.where(_T.kind == kind)
    if before_id is not None:
        stmt = stmt.where(_T.id < before_id)
    return list(db.scalars(stmt.order_by(_T.id.desc()).limit(limit)))


def customer_ledger(
    db: Session, shop_id: int, customer_id: int
) -> tuple[Customer, int, list[tuple[LedgerTransaction, int]]]:
    """Return every transaction for the customer, newest first, each with its running balance."""
    from app.modules.customers.service import get_customer

    customer = get_customer(db, shop_id, customer_id)
    rows = list(
        db.scalars(
            select(_T)
            .where(_T.shop_id == shop_id, _T.customer_id == customer.id)
            .order_by(_T.id)
        )
    )
    running = 0
    entries: list[tuple[LedgerTransaction, int]] = []
    for tx in rows:
        running += tx.balance_delta_paise
        entries.append((tx, running))
    entries.reverse()
    return customer, running, entries
