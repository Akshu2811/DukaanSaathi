"""Records and reads audit events. `record` never commits: the caller's transaction does."""

from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.audit.models import AuditEvent


def record(
    db: Session,
    *,
    shop_id: int | None,
    action: str,
    entity_type: str,
    entity_id: int | None,
    now: datetime,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
    actor_user_id: int | None = None,
) -> AuditEvent:
    # The signed-in user is put on the database session by the auth dependency (Round 3
    # Module 4), so every audited change made during a request records who made it. Writes with
    # no request (the owner script) and failed logins have no actor.
    if actor_user_id is None:
        actor_user_id = db.info.get("actor_user_id")
    event = AuditEvent(
        shop_id=shop_id,
        actor_user_id=actor_user_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        before=before,
        after=after,
        created_at=now,
    )
    db.add(event)
    return event


def changes(before: dict[str, Any], after: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Only the fields whose value changed, as (before, after)."""
    keys = [k for k in after if before.get(k) != after[k]]
    return {k: before.get(k) for k in keys}, {k: after[k] for k in keys}


def list_events(
    db: Session,
    shop_id: int,
    *,
    entity_type: str | None = None,
    entity_id: int | None = None,
    before_id: int | None = None,
    limit: int = 50,
) -> list[AuditEvent]:
    stmt = select(AuditEvent).where(AuditEvent.shop_id == shop_id)
    if entity_type is not None:
        stmt = stmt.where(AuditEvent.entity_type == entity_type)
    if entity_id is not None:
        stmt = stmt.where(AuditEvent.entity_id == entity_id)
    if before_id is not None:
        stmt = stmt.where(AuditEvent.id < before_id)
    return list(db.scalars(stmt.order_by(AuditEvent.id.desc()).limit(limit)))
