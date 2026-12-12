"""Shop-specific Memory API (Day 2): GET only, scoped to the signed-in session's shop."""

from fastapi import APIRouter

from app.core.db import DbSession
from app.modules.memory import service
from app.modules.memory.schemas import MemoryOut
from app.modules.shops.deps import ShopId

router = APIRouter(tags=["memory"])


@router.get("/memory", response_model=MemoryOut)
def get_memory(db: DbSession, shop_id: ShopId) -> dict:
    """Every confirmed product alias and verified customer alias of the session's shop. Read-only;
    aliases are added and removed only after an explicit confirmation (chat or alias endpoints)."""
    try:
        return service.list_memory(db, shop_id)
    finally:
        db.rollback()  # read-only: release the transaction
