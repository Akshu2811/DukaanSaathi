"""Resolves the shop for a request. Every customer and ledger query is scoped to it."""

from typing import Annotated

from fastapi import Depends, Header

from app.core.db import DbSession
from app.core.errors import NotFoundError
from app.modules.shops.models import DEFAULT_SHOP_ID, Shop


def get_shop_id(
    db: DbSession,
    x_shop_id: Annotated[
        int | None,
        Header(
            gt=0,
            description=(
                "Demo-level shop selection; defaults to shop 1. NOT authentication or "
                "authorization: any caller can choose any shop."
            ),
        ),
    ] = None,
) -> int:
    # There is no authentication yet: the shop comes from the X-Shop-Id header,
    # or the default shop when the header is absent. This separates data per shop for the
    # demo; it does not protect one shop's data from a client that sends another shop's id.
    shop_id = x_shop_id if x_shop_id is not None else DEFAULT_SHOP_ID
    if db.get(Shop, shop_id) is None:
        raise NotFoundError("SHOP_NOT_FOUND", f"Shop {shop_id} does not exist.")
    return shop_id


ShopId = Annotated[int, Depends(get_shop_id)]
