"""Purchases: plan (validate, write nothing), then record the purchase, its lines, the stock
movements and the audit row in one transaction (BEGIN IMMEDIATE). A retried confirmation with the
same idempotency key returns the original purchase; the same key for a different purchase is a
409. A correction is a reversal row that also takes the goods back out of stock.

Rules (approved decisions 1–3 and L7):
- payment_status follows from paid vs total: paid, partial or unpaid. The outstanding amount is
  recorded; supplier accounts and later supplier payments are out of scope.
- A paid amount needs its method (cash or UPI). It is never assumed.
- The purchase date defaults to today in the business timezone and is never in the future.
- Lines: active products of this shop, whole units where required, totals adding up to the
  purchase total. Products that do not track stock get no movement.
"""

from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, DomainError, NotFoundError
from app.core.idempotency import commit_or_conflict, find_replay
from app.modules.audit import service as audit
from app.modules.inventory import lines as stock_lines
from app.modules.inventory.lines import LineSpec, PlannedLine
from app.modules.inventory.models import StockMovement
from app.modules.purchases.models import Purchase, PurchaseLine

_P = Purchase


def _clean(text: str | None) -> str | None:
    if text is None:
        return None
    cleaned = " ".join(text.split())
    return cleaned or None


def payment_status(total: int, paid: int) -> str:
    return "unpaid" if paid == 0 else ("paid" if paid == total else "partial")


@dataclass(frozen=True)
class PurchasePlan:
    lines: list[PlannedLine]
    total_paise: int
    paid_paise: int
    paid_method: str | None
    payment_status: str
    supplier_name: str | None
    purchased_on: date
    note: str | None

    @property
    def outstanding_paise(self) -> int:
        return self.total_paise - self.paid_paise


def plan_purchase(
    db: Session,
    shop_id: int,
    *,
    lines: list[LineSpec],
    total_paise: int | None,
    paid_paise: int,
    paid_method: str | None,
    supplier_name: str | None,
    purchased_on: date | None,
    note: str | None,
    today: date,
) -> PurchasePlan:
    planned = stock_lines.plan_lines(db, shop_id, lines, "purchase")
    line_sum = sum(line.line_total_paise for line in planned)
    if total_paise is not None and total_paise != line_sum:
        raise DomainError(
            "PURCHASE_TOTAL_MISMATCH",
            "The purchase total must equal the sum of its lines.",
            details={"total_paise": total_paise, "lines_total_paise": line_sum},
        )
    if paid_paise > line_sum:
        raise DomainError(
            "PURCHASE_PAID_EXCEEDS_TOTAL",
            "The amount paid cannot be more than the purchase total.",
            details={"total_paise": line_sum, "paid_paise": paid_paise},
        )
    if paid_paise > 0 and paid_method is None:
        raise DomainError(
            "PAYMENT_METHOD_REQUIRED", "Say whether the amount paid was cash or UPI.", details={"paid_paise": paid_paise}
        )
    if paid_paise == 0 and paid_method is not None:
        raise DomainError("PAYMENT_METHOD_WITHOUT_PAYMENT", "A payment method was given but nothing was paid.")
    day = purchased_on or today
    if day > today:
        raise DomainError(
            "PURCHASE_DATE_IN_FUTURE",
            "A purchase date cannot be in the future.",
            details={"purchased_on": day.isoformat(), "today": today.isoformat()},
        )
    return PurchasePlan(
        lines=planned,
        total_paise=line_sum,
        paid_paise=paid_paise,
        paid_method=paid_method,
        payment_status=payment_status(line_sum, paid_paise),
        supplier_name=_clean(supplier_name),
        purchased_on=day,
        note=_clean(note),
    )


@dataclass(frozen=True)
class PurchaseResult:
    purchase: Purchase
    replayed: bool


def _line_key(lines: list[LineSpec] | list[PurchaseLine]) -> list[tuple[int, int, int]]:
    return [(x.product_id, x.quantity_milli, x.line_total_paise) for x in lines]


def record_purchase(
    db: Session,
    shop_id: int,
    *,
    lines: list[LineSpec],
    total_paise: int | None,
    paid_paise: int,
    paid_method: str | None,
    supplier_name: str | None,
    purchased_on: date | None,
    note: str | None,
    idempotency_key: str,
    now: datetime,
    today: date,
    commit: bool = True,
) -> PurchaseResult:
    supplier, clean_note = _clean(supplier_name), _clean(note)

    def same(p: Purchase) -> bool:
        return (
            p.kind == "purchase"
            and p.supplier_name == supplier
            and p.paid_paise == paid_paise
            and p.paid_method == paid_method
            and p.note == clean_note
            and (purchased_on is None or p.purchased_on == purchased_on)
            and (total_paise is None or p.total_paise == total_paise)
            and _line_key(p.lines) == _line_key(lines)
        )

    replay = find_replay(db, Purchase, shop_id, idempotency_key, same)
    if replay is not None:
        return PurchaseResult(replay, replayed=True)

    plan = plan_purchase(
        db, shop_id, lines=lines, total_paise=total_paise, paid_paise=paid_paise, paid_method=paid_method,
        supplier_name=supplier_name, purchased_on=purchased_on, note=note, today=today,
    )
    purchase = Purchase(
        shop_id=shop_id,
        kind="purchase",
        supplier_name=plan.supplier_name,
        purchased_on=plan.purchased_on,
        total_paise=plan.total_paise,
        paid_paise=plan.paid_paise,
        paid_method=plan.paid_method,
        payment_status=plan.payment_status,
        note=plan.note,
        idempotency_key=idempotency_key,
        created_at=now,
    )
    db.add(purchase)
    db.flush()
    movements = stock_lines.write_movements(
        db, shop_id, plan.lines, direction="purchase", key_prefix=f"purchase:{purchase.id}", now=now
    )
    for line, movement in zip(plan.lines, movements, strict=True):
        db.add(
            PurchaseLine(
                shop_id=shop_id,
                purchase_id=purchase.id,
                product_id=line.product.id,
                quantity_milli=line.quantity_milli,
                line_total_paise=line.line_total_paise,
                movement_id=movement.id if movement is not None else None,
            )
        )
    db.flush()
    db.refresh(purchase)
    audit.record(
        db, shop_id=shop_id, action="purchase.recorded", entity_type="purchase", entity_id=purchase.id, now=now,
        after={
            "supplier_name": plan.supplier_name, "purchased_on": plan.purchased_on.isoformat(),
            "total_paise": plan.total_paise, "paid_paise": plan.paid_paise, "paid_method": plan.paid_method,
            "payment_status": plan.payment_status,
            "lines": [
                {"product_id": x.product.id, "quantity_milli": x.quantity_milli, "line_total_paise": x.line_total_paise,
                 "stock_after_milli": x.stock_after_milli}
                for x in plan.lines
            ],
        },
    )  # fmt: skip
    if commit:
        commit_or_conflict(db)
    return PurchaseResult(purchase, replayed=False)


# --- Reads ---------------------------------------------------------------------------------


def get_purchase(db: Session, shop_id: int, purchase_id: int) -> Purchase:
    purchase = db.scalar(select(_P).where(_P.id == purchase_id, _P.shop_id == shop_id))
    if purchase is None:
        raise NotFoundError("PURCHASE_NOT_FOUND", f"Purchase {purchase_id} was not found.")
    return purchase


def reversal_ids_for(db: Session, shop_id: int, ids: list[int]) -> dict[int, int]:
    if not ids:
        return {}
    rows = db.execute(select(_P.reverses_id, _P.id).where(_P.shop_id == shop_id, _P.reverses_id.in_(ids)))
    return {original: rev for original, rev in rows}


def list_purchases(db: Session, shop_id: int, *, limit: int, before_id: int | None = None) -> list[Purchase]:
    stmt = select(_P).where(_P.shop_id == shop_id)
    if before_id is not None:
        stmt = stmt.where(_P.id < before_id)
    return list(db.scalars(stmt.order_by(_P.id.desc()).limit(limit)))


# --- Reversals -----------------------------------------------------------------------------


@dataclass(frozen=True)
class PurchaseReversalPlan:
    original: Purchase
    reason: str
    movements: list[StockMovement]
    stock: dict[int, tuple[int, int]]  # product_id -> (before, after)


def plan_purchase_reversal(db: Session, shop_id: int, *, purchase_id: int, reason: str) -> PurchaseReversalPlan:
    original = get_purchase(db, shop_id, purchase_id)
    if original.kind == "reversal":
        raise DomainError("CANNOT_REVERSE_REVERSAL", "A reversal cannot itself be reversed.")
    existing = reversal_ids_for(db, shop_id, [original.id]).get(original.id)
    if existing is not None:
        raise ConflictError(
            "ALREADY_REVERSED", f"Purchase {original.id} has already been reversed.", details={"reversal_id": existing}
        )
    clean = _clean(reason)
    if clean is None:
        raise DomainError("REVERSAL_REASON_REQUIRED", "A reason is required for a reversal.")
    ids = [line.movement_id for line in original.lines if line.movement_id is not None]
    movements = list(db.scalars(select(StockMovement).where(StockMovement.id.in_(ids)).order_by(StockMovement.id)))
    levels = stock_lines.stock_levels(db, shop_id, [m.product_id for m in movements])
    stock: dict[int, tuple[int, int]] = {}
    for m in movements:
        before = levels.get(m.product_id, 0)
        after = before - m.quantity_delta_milli
        stock[m.product_id] = (before, after)
        if after < 0:
            raise DomainError(
                "STOCK_WOULD_GO_NEGATIVE",
                "Some of these goods have already been sold or adjusted, so the purchase cannot be "
                "taken back out of stock.",
                details={"product_id": m.product_id, "stock_milli": before, "stock_after_milli": after},
            )
    return PurchaseReversalPlan(original, clean, movements, stock)


def record_purchase_reversal(
    db: Session,
    shop_id: int,
    *,
    purchase_id: int,
    reason: str,
    idempotency_key: str,
    now: datetime,
    commit: bool = True,
) -> PurchaseResult:
    replay = find_replay(
        db, Purchase, shop_id, idempotency_key, lambda p: p.kind == "reversal" and p.reverses_id == purchase_id
    )
    if replay is not None:
        return PurchaseResult(replay, replayed=True)
    plan = plan_purchase_reversal(db, shop_id, purchase_id=purchase_id, reason=reason)
    original = plan.original
    reversal = Purchase(
        shop_id=shop_id,
        kind="reversal",
        supplier_name=original.supplier_name,
        purchased_on=original.purchased_on,
        total_paise=-original.total_paise,
        paid_paise=-original.paid_paise,
        paid_method=original.paid_method,
        payment_status=payment_status(-original.total_paise, -original.paid_paise),
        reverses_id=original.id,
        reason=plan.reason,
        idempotency_key=idempotency_key,
        created_at=now,
    )
    db.add(reversal)
    db.flush()
    stock_lines.reverse_movements(
        db, shop_id, plan.movements, reason=plan.reason, key_prefix=f"purchase-reversal:{reversal.id}",
        now=now, allow_negative=False,
    )
    audit.record(
        db, shop_id=shop_id, action="purchase.reversed", entity_type="purchase", entity_id=original.id, now=now,
        after={"reversal_id": reversal.id, "reason": plan.reason,
               "stock": {str(pid): after for pid, (_before, after) in plan.stock.items()}},
    )  # fmt: skip
    if commit:
        commit_or_conflict(db)
    return PurchaseResult(reversal, replayed=False)
