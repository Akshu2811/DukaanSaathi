from typing import Annotated

from fastapi import APIRouter, Query, Response

from app.core.clock import Now
from app.core.db import DbSession
from app.core.limits import DbId
from app.modules.products import service
from app.modules.products.models import Product
from app.modules.products.schemas import (
    ProductAliasCreate,
    ProductAliasOut,
    ProductCreate,
    ProductOut,
    ProductUpdate,
    ProductWithStock,
)
from app.modules.inventory.stock import stock_of
from app.modules.shops.deps import ShopId

router = APIRouter(tags=["products"])


def with_stock(product: Product, stock: int) -> ProductWithStock:
    return ProductWithStock(
        **ProductOut.model_validate(product).model_dump(),
        stock_milli=stock if product.track_stock else None,
        stock_status=service.stock_status(product, stock),  # type: ignore[arg-type]
    )


@router.get("/products", response_model=list[ProductWithStock])
def list_products(
    db: DbSession,
    shop_id: ShopId,
    q: Annotated[str | None, Query(max_length=100)] = None,
    include_inactive: bool = False,
) -> list[ProductWithStock]:
    rows = service.list_products(db, shop_id, search=q, include_inactive=include_inactive)
    return [with_stock(p, s) for p, s in rows]


@router.post("/products", response_model=ProductWithStock, status_code=201)
def create_product(body: ProductCreate, db: DbSession, shop_id: ShopId, now: Now) -> ProductWithStock:
    product = service.create_product(db, shop_id, body, now)
    return with_stock(product, 0)


@router.get("/products/low-stock", response_model=list[ProductWithStock])
def low_stock(db: DbSession, shop_id: ShopId) -> list[ProductWithStock]:
    """Active stock-tracked products that are out of stock, or at or below their threshold."""
    return [with_stock(p, s) for p, s in service.low_stock(db, shop_id)]


@router.get("/products/{product_id}", response_model=ProductWithStock)
def get_product(product_id: DbId, db: DbSession, shop_id: ShopId) -> ProductWithStock:
    product = service.get_product(db, shop_id, product_id)
    return with_stock(product, stock_of(db, shop_id, product.id))


@router.patch("/products/{product_id}", response_model=ProductWithStock)
def update_product(
    product_id: DbId, body: ProductUpdate, db: DbSession, shop_id: ShopId, now: Now
) -> ProductWithStock:
    product = service.update_product(db, shop_id, product_id, body, now)
    return with_stock(product, stock_of(db, shop_id, product.id))


@router.post("/products/{product_id}/aliases", response_model=ProductAliasOut, status_code=201)
def add_alias(
    product_id: DbId, body: ProductAliasCreate, db: DbSession, shop_id: ShopId, now: Now
) -> ProductAliasOut:
    return ProductAliasOut.model_validate(service.add_alias(db, shop_id, product_id, body.alias, now))


@router.delete("/products/{product_id}/aliases/{alias_id}", status_code=204)
def delete_alias(product_id: DbId, alias_id: DbId, db: DbSession, shop_id: ShopId, now: Now) -> Response:
    service.delete_alias(db, shop_id, product_id, alias_id, now)
    return Response(status_code=204)
