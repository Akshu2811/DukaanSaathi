from typing import Annotated

from fastapi import APIRouter, Query, Response

from app.core.clock import Now
from app.core.db import DbSession
from app.modules.customers.schemas import CustomerBrief
from app.modules.ledger import service
from app.modules.ledger.models import LedgerTransaction, TransactionKind
from app.modules.ledger.schemas import (
    CustomerLedgerOut,
    LedgerEntryOut,
    RecordResultOut,
    RepaymentCommit,
    RepaymentInput,
    RepaymentPreviewOut,
    ReversalCommit,
    ReversalInput,
    ReversalPreviewOut,
    SaleCommit,
    SaleInput,
    SalePreviewOut,
    TransactionOut,
)
from app.modules.shops.deps import ShopId

router = APIRouter(tags=["ledger"])


def _out(tx: LedgerTransaction, reversed_by: dict[int, int]) -> TransactionOut:
    return TransactionOut(
        id=tx.id,
        kind=tx.kind,
        customer=CustomerBrief.model_validate(tx.customer) if tx.customer else None,
        total_paise=tx.total_paise,
        cash_paise=tx.cash_paise,
        upi_paise=tx.upi_paise,
        credit_paise=tx.credit_paise,
        repayment_paise=tx.repayment_paise,
        repayment_method=tx.repayment_method,
        balance_delta_paise=tx.balance_delta_paise,
        note=tx.note,
        reason=tx.reason,
        reverses_id=tx.reverses_id,
        reversed_by_id=reversed_by.get(tx.id),
        occurred_at=tx.occurred_at,
        created_at=tx.created_at,
    )


# Public name for other modules (the assistant returns saved transactions in this shape).
transaction_out = _out


def _brief(customer: object | None) -> CustomerBrief | None:
    return CustomerBrief.model_validate(customer) if customer is not None else None


def _result(result: service.RecordResult, response: Response) -> RecordResultOut:
    # 201 when a row was created; 200 when an idempotent retry returns the existing row.
    response.status_code = 200 if result.replayed else 201
    return RecordResultOut(
        transaction=_out(result.transaction, {}),
        customer_balance_paise=result.customer_balance_paise,
        replayed=result.replayed,
    )


# --- Sales -------------------------------------------------------------------------------


@router.post("/ledger/sales/preview", response_model=SalePreviewOut)
def preview_sale(body: SaleInput, db: DbSession, shop_id: ShopId) -> SalePreviewOut:
    plan = service.plan_sale(
        db,
        shop_id,
        customer_id=body.customer_id,
        total_paise=body.total_paise,
        cash_paise=body.cash_paise,
        upi_paise=body.upi_paise,
        credit_paise=body.credit_paise,
        note=body.note,
        identity_confirmed=body.identity_confirmed,
    )
    return SalePreviewOut(
        customer=_brief(plan.customer),
        total_paise=plan.total_paise,
        cash_paise=plan.cash_paise,
        upi_paise=plan.upi_paise,
        credit_paise=plan.credit_paise,
        note=plan.note,
        balance_before_paise=plan.balance_before_paise,
        balance_after_paise=plan.balance_after_paise,
    )


@router.post("/ledger/sales", response_model=RecordResultOut, status_code=201)
def record_sale(
    body: SaleCommit, db: DbSession, shop_id: ShopId, now: Now, response: Response
) -> RecordResultOut:
    result = service.record_sale(
        db,
        shop_id,
        customer_id=body.customer_id,
        total_paise=body.total_paise,
        cash_paise=body.cash_paise,
        upi_paise=body.upi_paise,
        credit_paise=body.credit_paise,
        note=body.note,
        idempotency_key=body.idempotency_key,
        now=now,
        identity_confirmed=body.identity_confirmed,
    )
    return _result(result, response)


# --- Repayments --------------------------------------------------------------------------


@router.post("/ledger/repayments/preview", response_model=RepaymentPreviewOut)
def preview_repayment(body: RepaymentInput, db: DbSession, shop_id: ShopId) -> RepaymentPreviewOut:
    plan = service.plan_repayment(
        db,
        shop_id,
        customer_id=body.customer_id,
        amount_paise=body.amount_paise,
        method=body.method,
        note=body.note,
        identity_confirmed=body.identity_confirmed,
    )
    return RepaymentPreviewOut(
        customer=CustomerBrief.model_validate(plan.customer),
        amount_paise=plan.amount_paise,
        method=plan.method,
        note=plan.note,
        balance_before_paise=plan.balance_before_paise,
        balance_after_paise=plan.balance_after_paise,
    )


@router.post("/ledger/repayments", response_model=RecordResultOut, status_code=201)
def record_repayment(
    body: RepaymentCommit, db: DbSession, shop_id: ShopId, now: Now, response: Response
) -> RecordResultOut:
    result = service.record_repayment(
        db,
        shop_id,
        customer_id=body.customer_id,
        amount_paise=body.amount_paise,
        method=body.method,
        note=body.note,
        idempotency_key=body.idempotency_key,
        now=now,
        identity_confirmed=body.identity_confirmed,
    )
    return _result(result, response)


# --- Reversals ---------------------------------------------------------------------------


@router.post(
    "/ledger/transactions/{transaction_id}/reversal/preview", response_model=ReversalPreviewOut
)
def preview_reversal(
    transaction_id: int, body: ReversalInput, db: DbSession, shop_id: ShopId
) -> ReversalPreviewOut:
    plan = service.plan_reversal(db, shop_id, transaction_id=transaction_id, reason=body.reason)
    return ReversalPreviewOut(
        original=_out(plan.original, {}),
        balance_before_paise=plan.balance_before_paise,
        balance_after_paise=plan.balance_after_paise,
    )


@router.post(
    "/ledger/transactions/{transaction_id}/reversal",
    response_model=RecordResultOut,
    status_code=201,
)
def record_reversal(
    transaction_id: int,
    body: ReversalCommit,
    db: DbSession,
    shop_id: ShopId,
    now: Now,
    response: Response,
) -> RecordResultOut:
    result = service.record_reversal(
        db,
        shop_id,
        transaction_id=transaction_id,
        reason=body.reason,
        idempotency_key=body.idempotency_key,
        now=now,
    )
    return _result(result, response)


# --- Reads -------------------------------------------------------------------------------


@router.get("/ledger/transactions", response_model=list[TransactionOut])
def list_transactions(
    db: DbSession,
    shop_id: ShopId,
    customer_id: int | None = None,
    kind: TransactionKind | None = None,
    before_id: int | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[TransactionOut]:
    rows = service.list_transactions(
        db, shop_id, customer_id=customer_id, kind=kind, before_id=before_id, limit=limit
    )
    reversed_by = service.reversal_ids_for(db, shop_id, [tx.id for tx in rows])
    return [_out(tx, reversed_by) for tx in rows]


@router.get("/ledger/transactions/{transaction_id}", response_model=TransactionOut)
def get_transaction(transaction_id: int, db: DbSession, shop_id: ShopId) -> TransactionOut:
    tx = service.get_transaction(db, shop_id, transaction_id)
    return _out(tx, service.reversal_ids_for(db, shop_id, [tx.id]))


@router.get("/customers/{customer_id}/ledger", response_model=CustomerLedgerOut)
def customer_ledger(customer_id: int, db: DbSession, shop_id: ShopId) -> CustomerLedgerOut:
    customer, balance, entries = service.customer_ledger(db, shop_id, customer_id)
    reversed_by = service.reversal_ids_for(db, shop_id, [tx.id for tx, _ in entries])
    return CustomerLedgerOut(
        customer=CustomerBrief.model_validate(customer),
        balance_paise=balance,
        entries=[
            LedgerEntryOut(**_out(tx, reversed_by).model_dump(), balance_after_paise=after)
            for tx, after in entries
        ],
    )
