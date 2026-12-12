"""POST /api/auth/login, POST /api/auth/register, POST /api/auth/logout, GET /api/auth/me."""

from datetime import datetime

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from app.core.clock import Now
from app.core.db import DbSession
from app.core.errors import ConflictError, DomainError
from app.modules.auth import service
from app.modules.auth.dependencies import COOKIE_NAME, CurrentUserDep
from app.modules.shops.models import Shop

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # No length limits here: an over-long value is simply a wrong login, so the service bounds the
    # work and answers LOGIN_FAILED (validation errors never repeat input, see core/errors.py).
    username: str
    password: str


class MeOut(BaseModel):
    user_id: int
    username: str
    shop_id: int
    shop_name: str


def _me(db: DbSession, user_id: int, username: str, shop_id: int) -> MeOut:
    shop = db.get(Shop, shop_id)
    return MeOut(user_id=user_id, username=username, shop_id=shop_id, shop_name=shop.name if shop else "")


def _set_cookie(response: Response, request: Request, token: str, expires_at: datetime, now: datetime) -> None:
    settings = request.app.state.settings
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=int((expires_at - now).total_seconds()),
        path="/api",
        httponly=True,
        samesite="lax",
        secure=settings.auth_cookie_secure,
    )


@router.post("/login", response_model=MeOut)
async def login(body: LoginIn, request: Request, response: Response) -> MeOut:
    # Async on purpose: the admission gate (gate.py) decides first, holding no thread, whether this
    # login may run (at most 4 at once, 64 waiting; beyond that 503 LOGIN_BUSY with nothing done).
    # Only an admitted login opens a database session and checks the password, in a worker thread.
    state = request.app.state
    settings = state.settings

    def work() -> tuple[service.LoginResult, MeOut, datetime]:
        now = state.clock()
        with state.session_factory() as db:
            result = service.login(
                db,
                username=body.username,
                password=body.password,
                now=now,
                scrypt_n=settings.auth_scrypt_n,
                session_hours=settings.auth_session_hours,
                throttle=state.login_throttle,
            )
            user = result.user
            return result, _me(db, user.id, user.username, user.shop_id), now

    result, me, now = await state.login_gate.run(work)
    _set_cookie(response, request, result.token, result.expires_at, now)
    return me


class RegisterIn(BaseModel):
    """A new shop and its owner. The lengths only bound the work; the service applies the real rules
    (and a validation error never repeats what was sent, see core/errors.py)."""

    model_config = ConfigDict(extra="forbid")

    shop_name: str = Field(max_length=200)
    username: str = Field(max_length=service.MAX_USERNAME_INPUT)
    password: str = Field(max_length=1024)


@router.post("/register", response_model=MeOut, status_code=201)
async def register(body: RegisterIn, request: Request, response: Response) -> MeOut:
    """Sign-up: a new shop with its owner, then signed in. On unless AUTH_SIGNUP_ENABLED=false.

    This is the only route that writes without a session, and anyone who can reach the app may use
    it, so it is bounded two ways: at most AUTH_SIGNUP_MAX_PER_HOUR shops are created per hour
    (signup_limit.py), and it runs through the login admission gate, so password hashing here is
    bounded like a login's. The shop and owner are made by the same service call as
    scripts/manage_users.py (one transaction, audited). A new owner sees only their own, empty shop.
    """
    state = request.app.state
    settings = state.settings
    if not settings.auth_signup_enabled:
        raise DomainError("SIGNUP_DISABLED", "Sign-up is turned off for this shop server.", status_code=403)

    def work() -> tuple[service.LoginResult, MeOut, datetime]:
        now = state.clock()
        if not state.signup_limit.reserve(now):
            raise DomainError(
                "SIGNUP_LOCKED", "Too many new shops were created just now. Try again later.", status_code=429
            )
        with state.session_factory() as db:
            try:
                service.create_shop_with_owner(
                    db, shop_name=body.shop_name, username=body.username, password=body.password,
                    now=now, scrypt_n=settings.auth_scrypt_n,
                )
            except ConflictError as exc:
                state.signup_limit.release(now)
                if exc.code != "SHOP_NAME_TAKEN":
                    raise
                # The script's message names the other shop's id and a command-line flag; a stranger
                # signing up is told only that the name is taken.
                raise ConflictError("SHOP_NAME_TAKEN", "A shop with this name already exists.") from None
            except Exception:
                state.signup_limit.release(now)  # nothing was created, so the place is given back
                raise
            # Signed in through the ordinary login, so the session, its audit event and the cookie
            # are exactly a login's.
            result = service.login(
                db, username=body.username, password=body.password, now=now,
                scrypt_n=settings.auth_scrypt_n, session_hours=settings.auth_session_hours,
                throttle=state.login_throttle,
            )
            user = result.user
            return result, _me(db, user.id, user.username, user.shop_id), now

    result, me, now = await state.login_gate.run(work)
    _set_cookie(response, request, result.token, result.expires_at, now)
    return me


@router.post("/logout", status_code=204)
def logout(request: Request, db: DbSession, now: Now) -> Response:
    """Revokes this session (if any) and clears the cookie. Always 204."""
    token = request.cookies.get(COOKIE_NAME)
    if token:
        service.logout(db, token, now)
    response = Response(status_code=204)
    response.delete_cookie(COOKIE_NAME, path="/api", httponly=True, samesite="lax",
                           secure=request.app.state.settings.auth_cookie_secure)
    return response


@router.get("/me", response_model=MeOut)
def me(user: CurrentUserDep, db: DbSession) -> MeOut:
    result = _me(db, user.id, user.username, user.shop_id)
    db.rollback()
    return result
