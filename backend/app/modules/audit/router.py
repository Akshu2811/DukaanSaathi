from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Query
from pydantic import BaseModel, ConfigDict

from app.core.db import DbSession
from app.core.limits import DbId
from app.modules.audit import service
from app.modules.shops.deps import ShopId

router = APIRouter(tags=["audit"])


class AuditEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    actor_user_id: int | None
    action: str
    entity_type: str
    entity_id: int | None
    before: dict[str, Any] | None
    after: dict[str, Any] | None
    created_at: datetime


@router.get("/audit-events", response_model=list[AuditEventOut])
def list_audit_events(
    db: DbSession,
    shop_id: ShopId,
    entity_type: Annotated[str | None, Query(max_length=32)] = None,
    entity_id: DbId | None = None,
    before_id: DbId | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[Any]:
    """This shop's audit log, newest first. Read-only; rows are never changed or deleted."""
    return service.list_events(
        db, shop_id, entity_type=entity_type, entity_id=entity_id, before_id=before_id, limit=limit
    )
