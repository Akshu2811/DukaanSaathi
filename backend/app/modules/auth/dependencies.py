"""The signed-in user for a request, from the session cookie.

Every business route depends on this (through ``ShopId`` and the router-level dependency in
``main.py``). It also puts the user's id on the database session (``db.info``), so audit rows
written during the request record who made the change.
"""

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request

from app.core.clock import Now
from app.core.db import DbSession
from app.core.errors import DomainError
from app.modules.auth import service

COOKIE_NAME = "ds_session"


class NotAuthenticated(DomainError):
    status_code = 401


@dataclass(frozen=True)
class CurrentUser:
    id: int
    shop_id: int
    username: str


def get_current_user(request: Request, db: DbSession, now: Now) -> CurrentUser:
    token = request.cookies.get(COOKIE_NAME)
    found = service.current(db, token, now) if token else None
    if found is None:
        raise NotAuthenticated("NOT_AUTHENTICATED", "Please sign in.")
    user, _session = found
    db.info["actor_user_id"] = user.id
    return CurrentUser(id=user.id, shop_id=user.shop_id, username=user.username)


CurrentUserDep = Annotated[CurrentUser, Depends(get_current_user)]
