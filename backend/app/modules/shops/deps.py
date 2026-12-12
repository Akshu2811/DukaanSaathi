"""Resolves the shop for a request from the signed-in session (Round 3, Module 4).

Every business query is scoped to this shop. Before Module 4 the shop came from the optional
`X-Shop-Id` header, which any client could change. Now the session decides: the header is
optional and, when sent, must name the session's own shop, otherwise the request is refused with
403 `SHOP_ACCESS_DENIED`. A user belongs to exactly one shop.
"""

from typing import Annotated

from fastapi import Depends, Header

from app.core.errors import DomainError
from app.modules.auth.dependencies import CurrentUserDep


def get_shop_id(
    user: CurrentUserDep,
    x_shop_id: Annotated[
        int | None,
        Header(
            gt=0,
            description=(
                "Optional. The shop comes from the signed-in session; if sent, this must be the "
                "session's own shop or the request is refused (403 SHOP_ACCESS_DENIED)."
            ),
        ),
    ] = None,
) -> int:
    if x_shop_id is not None and x_shop_id != user.shop_id:
        raise DomainError(
            "SHOP_ACCESS_DENIED", "This account cannot use that shop.", status_code=403
        )
    return user.shop_id


ShopId = Annotated[int, Depends(get_shop_id)]
