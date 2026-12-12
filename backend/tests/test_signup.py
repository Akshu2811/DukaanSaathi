"""Sign-up (POST /api/auth/register): anyone may create a shop and its owner, unless it is turned off.

It is the only route that writes without a session, so these tests pin what bounds it: it can be
turned off, a refused request creates nothing, the number of new shops per hour is limited, and a
successful sign-up gives the new owner a session for their own shop only.
"""

from datetime import timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.core.config import Settings
from app.main import create_app
from app.modules.auth.dependencies import COOKIE_NAME
from app.modules.auth.models import User
from app.modules.shops.models import Shop
from tests.conftest import FakeClock

PASSWORD = "chai-and-biscuits-42"


def details(**overrides: object) -> dict[str, object]:
    body: dict[str, object] = {
        "shop_name": "Lakshmi Stores",
        "username": "lakshmi",
        "password": PASSWORD,
    }
    body.update(overrides)
    return body


@pytest.fixture
def signup_app(app: FastAPI) -> FastAPI:
    """Sign-up is on by default."""
    return app


@pytest.fixture
def visitor(anonymous_client: TestClient) -> TestClient:
    """Someone with no session."""
    return anonymous_client


def counts(app: FastAPI) -> tuple[int, int]:
    with app.state.session_factory() as db:
        result = (db.scalar(select(func.count()).select_from(Shop)), db.scalar(select(func.count()).select_from(User)))
        db.rollback()
    return result  # type: ignore[return-value]


def error_code(response: object) -> str:
    return response.json()["error"]["code"]  # type: ignore[attr-defined]


# --- it can be turned off -------------------------------------------------------------------------


def test_sign_up_can_be_turned_off(migrated_settings: Settings, clock: FakeClock) -> None:
    application = create_app(migrated_settings.model_copy(update={"auth_signup_enabled": False}))
    application.state.clock = clock
    with TestClient(application) as client:
        before = counts(application)
        response = client.post("/api/auth/register", json=details())
        assert response.status_code == 403
        assert error_code(response) == "SIGNUP_DISABLED"
        assert COOKIE_NAME not in client.cookies
        assert counts(application) == before
        assert client.get("/api/capabilities").json()["signup_enabled"] is False


# --- on: the happy path ---------------------------------------------------------------------------


def test_sign_up_creates_a_shop_and_signs_its_owner_in(signup_app: FastAPI, visitor: TestClient) -> None:
    before = counts(signup_app)
    assert visitor.get("/api/capabilities").json()["signup_enabled"] is True

    response = visitor.post("/api/auth/register", json=details(shop_name="  Lakshmi   Stores ", username=" Lakshmi "))
    assert response.status_code == 201
    me = response.json()
    assert me["shop_name"] == "Lakshmi Stores" and me["username"] == "lakshmi"
    assert counts(signup_app) == (before[0] + 1, before[1] + 1)

    # The cookie is a real session, for the new shop only.
    assert visitor.get("/api/auth/me").json() == me
    assert visitor.get("/api/customers").json() == []
    assert [shop["id"] for shop in visitor.get("/api/shops").json()] == [me["shop_id"]]
    assert visitor.get("/api/customers", headers={"X-Shop-Id": "1"}).status_code == 403

    # The password is stored hashed, and the ordinary login works with it afterwards.
    with signup_app.state.session_factory() as db:
        user = db.scalar(select(User).where(User.username == "lakshmi"))
        assert user is not None and PASSWORD not in user.password_hash
        db.rollback()
    visitor.post("/api/auth/logout")
    assert visitor.post("/api/auth/login", json={"username": "lakshmi", "password": PASSWORD}).status_code == 200


def test_the_response_and_errors_never_contain_the_password(visitor: TestClient) -> None:
    ok = visitor.post("/api/auth/register", json=details())
    assert PASSWORD not in ok.text
    for bad in (details(username="x"), details(shop_name="  "), {"shop_name": "A", "password": PASSWORD}):
        response = visitor.post("/api/auth/register", json=bad)
        assert response.status_code >= 400
        assert PASSWORD not in response.text


# --- on: refusals create nothing ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("change", "status", "code"),
    [
        ({"password": "short"}, 422, "PASSWORD_TOO_WEAK"),
        ({"username": "no spaces allowed"}, 422, "USERNAME_INVALID"),
        ({"shop_name": "   "}, 422, "SHOP_NAME_REQUIRED"),
        ({"shop_name": "x" * 201}, 422, "VALIDATION_ERROR"),
        ({"extra": "field"}, 422, "VALIDATION_ERROR"),
        ({"signup_code": "left-over-field"}, 422, "VALIDATION_ERROR"),
    ],
)
def test_a_refused_sign_up_creates_nothing_and_signs_no_one_in(
    signup_app: FastAPI, visitor: TestClient, change: dict[str, object], status: int, code: str
) -> None:
    before = counts(signup_app)
    response = visitor.post("/api/auth/register", json=details(**change))
    assert (response.status_code, error_code(response)) == (status, code)
    assert counts(signup_app) == before
    assert COOKIE_NAME not in visitor.cookies
    assert visitor.get("/api/auth/me").status_code == 401


def test_a_taken_username_or_shop_name_is_refused_without_naming_the_other_shop(
    signup_app: FastAPI, visitor: TestClient
) -> None:
    assert visitor.post("/api/auth/register", json=details()).status_code == 201
    visitor.post("/api/auth/logout")
    before = counts(signup_app)

    same_user = visitor.post("/api/auth/register", json=details(shop_name="Another Shop"))
    assert (same_user.status_code, error_code(same_user)) == (409, "USERNAME_TAKEN")

    same_shop = visitor.post("/api/auth/register", json=details(shop_name="lakshmi  STORES", username="someone"))
    assert (same_shop.status_code, error_code(same_shop)) == (409, "SHOP_NAME_TAKEN")
    error = same_shop.json()["error"]
    assert error["details"] == {} and "allow-duplicate" not in error["message"]

    assert counts(signup_app) == before
    assert visitor.get("/api/auth/me").status_code == 401


def test_only_so_many_shops_can_be_created_per_hour(migrated_settings: Settings, clock: FakeClock) -> None:
    application = create_app(migrated_settings.model_copy(update={"auth_signup_max_per_hour": 2}))
    application.state.clock = clock
    with TestClient(application) as client:

        def sign_up(n: int, **change: object) -> object:
            client.cookies.clear()
            return client.post("/api/auth/register", json=details(shop_name=f"Shop {n}", username=f"owner{n}x", **change))

        # A refused request does not use up a place.
        assert error_code(sign_up(0, password="short")) == "PASSWORD_TOO_WEAK"
        assert sign_up(1).status_code == 201  # type: ignore[attr-defined]
        assert sign_up(2).status_code == 201  # type: ignore[attr-defined]

        before = counts(application)
        third = sign_up(3)
        assert (third.status_code, error_code(third)) == (429, "SIGNUP_LOCKED")  # type: ignore[attr-defined]
        assert counts(application) == before
        assert COOKIE_NAME not in client.cookies

        # Signing in is not affected, and the limit lifts when the hour has passed.
        assert client.post("/api/auth/login", json={"username": "owner1x", "password": PASSWORD}).status_code == 200
        clock.now += timedelta(minutes=61)
        assert sign_up(3).status_code == 201  # type: ignore[attr-defined]


def test_a_cross_site_page_cannot_submit_the_sign_up(visitor: TestClient) -> None:
    response = visitor.post("/api/auth/register", json=details(), headers={"Origin": "https://evil.example"})
    assert response.status_code == 403
    assert visitor.get("/api/auth/me").status_code == 401


def test_the_audit_log_records_the_new_shop_and_owner(visitor: TestClient) -> None:
    visitor.post("/api/auth/register", json=details())
    actions = [event["action"] for event in visitor.get("/api/audit-events").json()]
    assert {"shop.created", "user.created", "auth.login"} <= set(actions)
