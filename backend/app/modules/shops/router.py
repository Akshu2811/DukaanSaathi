from datetime import datetime

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.core.clock import Now
from app.core.db import DbSession
from app.core.errors import DomainError
from app.modules.shops.models import Shop

router = APIRouter(tags=["shops"])


class ShopCreate(BaseModel):
    name: str = Field(max_length=100)


class ShopOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    created_at: datetime


@router.get("/shops", response_model=list[ShopOut])
def list_shops(db: DbSession) -> list[Shop]:
    return list(db.scalars(select(Shop).order_by(Shop.id)))


@router.post("/shops", response_model=ShopOut, status_code=201)
def create_shop(body: ShopCreate, db: DbSession, now: Now) -> Shop:
    name = " ".join(body.name.split())
    if not name:
        raise DomainError("SHOP_NAME_REQUIRED", "Shop name is required.")
    shop = Shop(name=name, created_at=now)
    db.add(shop)
    db.commit()
    return shop
