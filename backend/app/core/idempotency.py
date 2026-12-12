"""Idempotent writes for every module except the Round 2 ledger (which keeps its own copy).

A write carries a client-generated key, unique per shop in its table. Retrying with the same
key and the same request returns the original row (`replayed: true`); the same key with a
different request is refused with 409 IDEMPOTENCY_KEY_REUSED. Every transaction starts with
BEGIN IMMEDIATE (app/core/db.py), so the replay check and the insert that follows cannot
interleave with another request's write.
"""

from collections.abc import Callable
from typing import Any, Protocol, TypeVar

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ConflictError


class _Keyed(Protocol):
    id: Any
    shop_id: Any
    idempotency_key: Any


T = TypeVar("T", bound=_Keyed)


def find_replay(
    db: Session, model: type[T], shop_id: int, idempotency_key: str, same_request: Callable[[T], bool]
) -> T | None:
    existing = db.scalar(
        select(model).where(model.shop_id == shop_id, model.idempotency_key == idempotency_key)  # type: ignore[arg-type]
    )
    if existing is None:
        return None
    if not same_request(existing):
        raise ConflictError(
            "IDEMPOTENCY_KEY_REUSED",
            "This confirmation key was already used for a different request.",
            details={"id": existing.id},
        )
    return existing


def commit_or_conflict(db: Session) -> None:
    """Commit; a constraint violation (a write saved at the same moment) becomes a 409."""
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(
            "WRITE_CONFLICT",
            "This conflicts with a change saved at the same time. Please check and retry.",
        ) from exc
