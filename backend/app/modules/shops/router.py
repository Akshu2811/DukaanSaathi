"""Shops. Since Round 3 Module 4 shops are created only by `scripts/manage_users.py` (with their
owner); the API lists only the signed-in user's own shop and has no way to create one (L5)."""

from datetime import datetime

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict

from app.core.db import DbSession
from app.modules.shops.deps import ShopId
from app.modules.shops.models import Shop

router = APIRouter(tags=["shops"])


class ShopOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    created_at: datetime


@router.get("/shops", response_model=list[ShopOut])
def list_shops(db: DbSession, shop_id: ShopId) -> list[Shop]:
    """The signed-in user's shop (a list, as before Module 4, so the response shape is unchanged)."""
    shop = db.get(Shop, shop_id)
    db.rollback()
    return [shop] if shop is not None else []
