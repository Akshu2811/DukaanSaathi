"""Round 3, Module 4: users, passwords, sessions, login / logout / me, lockout and the owner script."""

import hashlib
import io
import json
import threading
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from app.core.config import Settings
from app.modules.audit.models import AuditEvent
from app.modules.auth import service
from app.modules.auth.dependencies import COOKIE_NAME
from app.modules.auth.models import AuthSession, User
from app.modules.auth.passwords import hash_password, verify_password
from scripts import manage_users
from tests.conftest import FakeClock

PASSWORD = "chai-and-biscuits"


@pytest.fixture
def client(anonymous_client: TestClient) -> TestClient:
    """These tests sign in themselves."""
    return anonymous_client


def _owner(app: FastAPI, username: str = "ramesh", password: str = PASSWORD, shop_id: int = 1) -> int:
    with app.state.session_factory() as db:
        return service.create_user(db, shop_id=shop_id, username=username, password=password,
                                   now=app.state.clock(), scrypt_n=2**10).id


def _login(client: TestClient, username: str = "ramesh", password: str = PASSWORD):  # type: ignore[no-untyped-def]
    return client.post("/api/auth/login", json={"username": username, "password": password})


def _events(app: FastAPI, action: str) -> list[AuditEvent]:
    with app.state.session_factory() as db:
        return list(db.scalars(select(AuditEvent).where(AuditEvent.action == action).order_by(AuditEvent.id)))


# Passwords ------------------------------------------------------------------------------------


def test_hashes_are_salted_scrypt_with_their_cost_stored() -> None:
    first, second = hash_password(PASSWORD, n=2**10), hash_password(PASSWORD, n=2**10)
    assert first != second  # a unique salt per hash
    scheme, n, r, p, salt, key = first.split("$")
    assert (scheme, n, r, p) == ("scrypt", "1024", "8", "1")
    assert PASSWORD not in first
    assert verify_password(PASSWORD, first) and not verify_password(PASSWORD + "x", first)
    # A hash keeps working whatever the current setting is: its own cost is used.
    assert verify_password(PASSWORD, hash_password(PASSWORD, n=2**11))


@pytest.mark.parametrize("stored", ["", "garbage", "bcrypt$1$2$3$4$5", "scrypt$3$8$1$AAAA$AAAA", "scrypt$x$8$1$a$b"])
def test_a_malformed_hash_never_verifies(stored: str) -> None:
    assert verify_password(PASSWORD, stored) is False


# Login -----------------------------------------------------------------------------------------


def test_login_sets_a_hardened_cookie_and_stores_only_the_token_hash(app: FastAPI, client: TestClient) -> None:
    user_id = _owner(app)
    response = _login(client, "  Ramesh ")  # usernames are trimmed and case-insensitive
    assert response.status_code == 200, response.text
    assert response.json() == {"user_id": user_id, "username": "ramesh", "shop_id": 1, "shop_name": "My Shop"}
    cookie = response.headers["set-cookie"]
    assert cookie.startswith(f"{COOKIE_NAME}=")
    lowered = cookie.lower()
    assert "httponly" in lowered and "samesite=lax" in lowered and "path=/api" in lowered and "max-age=43200" in lowered
    token = client.cookies[COOKIE_NAME]
    with app.state.session_factory() as db:
        session = db.scalars(select(AuthSession)).one()
        assert session.token_hash == hashlib.sha256(token.encode()).hexdigest() and token not in session.token_hash
    assert client.get("/api/auth/me").json()["username"] == "ramesh"
    assert "password" not in response.text and "hash" not in response.text
    login = _events(app, "auth.login")
    assert [(e.shop_id, e.actor_user_id, e.entity_id) for e in login] == [(1, user_id, user_id)]


def test_me_without_a_session_is_401(client: TestClient) -> None:
    response = client.get("/api/auth/me")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "NOT_AUTHENTICATED"
    client.cookies.set(COOKIE_NAME, "not-a-real-token", path="/api")
    assert client.get("/api/auth/me").status_code == 401


def test_unknown_user_wrong_password_and_inactive_user_look_the_same(app: FastAPI, client: TestClient) -> None:
    _owner(app)
    _owner(app, "sita")
    with app.state.session_factory() as db:
        service.set_active(db, username="sita", active=False, now=app.state.clock())
    answers = [_login(client, "nobody"), _login(client, "ramesh", "wrong-password"), _login(client, "sita")]
    assert {r.status_code for r in answers} == {401}
    assert len({json.dumps(r.json()) for r in answers}) == 1
    assert answers[0].json()["error"] == {"code": "LOGIN_FAILED", "message": "Wrong username or password.", "details": {}}
    assert COOKIE_NAME not in client.cookies
    failed = _events(app, "auth.login_failed")
    assert [(e.shop_id, e.after) for e in failed] == [
        (None, {"reason": "unknown_user"}),  # no shop: invisible through the API
        (1, {"reason": "wrong_password"}),
        (1, {"reason": "inactive_user"}),
    ]
    # Neither the attempted password nor the unknown username is stored anywhere in the log.
    with app.state.session_factory() as db:
        dump = json.dumps([[e.before, e.after] for e in db.scalars(select(AuditEvent))])
    assert "wrong-password" not in dump and "nobody" not in dump and PASSWORD not in dump


def test_a_huge_password_is_refused_without_being_echoed(app: FastAPI, client: TestClient) -> None:
    _owner(app)
    secret = "S3cret!" * 2000
    response = _login(client, "ramesh", secret)
    assert response.status_code == 401 and "S3cret!" not in response.text


def test_repeated_failures_lock_the_username_then_the_window_passes(
    app: FastAPI, client: TestClient, clock: FakeClock
) -> None:
    _owner(app)
    for _ in range(5):
        assert _login(client, "ramesh", "wrong-password").status_code == 401
    locked = _login(client, "ramesh")  # even the right password is refused while locked
    assert locked.status_code == 429 and locked.json()["error"]["code"] == "LOGIN_LOCKED"
    assert _login(client, "someone-else").status_code == 401  # other usernames are not locked
    clock.set("2026-11-28T06:15:00")
    assert _login(client, "ramesh").status_code == 200


def test_a_success_clears_earlier_failures(app: FastAPI, client: TestClient) -> None:
    _owner(app)
    for _ in range(4):
        _login(client, "ramesh", "wrong-password")
    assert _login(client, "ramesh").status_code == 200
    for _ in range(4):
        _login(client, "ramesh", "wrong-password")
    assert _login(client, "ramesh").status_code == 200


# Sessions --------------------------------------------------------------------------------------


def test_logout_revokes_the_session_on_the_server(app: FastAPI, client: TestClient) -> None:
    _owner(app)
    _login(client)
    token = client.cookies[COOKIE_NAME]
    response = client.post("/api/auth/logout")
    assert response.status_code == 204
    assert f"{COOKIE_NAME}=" in response.headers["set-cookie"] and "max-age=0" in response.headers["set-cookie"].lower()
    # A copy of the old cookie no longer works: the session is revoked, not just forgotten.
    client.cookies.set(COOKIE_NAME, token, path="/api")
    assert client.get("/api/auth/me").status_code == 401
    assert len(_events(app, "auth.logout")) == 1
    client.cookies.clear()
    assert client.post("/api/auth/logout").status_code == 204  # no session: still 204, nothing logged
    assert len(_events(app, "auth.logout")) == 1


def test_a_session_expires_after_the_configured_hours(app: FastAPI, client: TestClient, clock: FakeClock) -> None:
    _owner(app)
    _login(client)
    clock.set("2026-11-28T17:59:59")
    assert client.get("/api/auth/me").status_code == 200
    clock.set("2026-11-28T18:00:00")  # 12 hours after login
    assert client.get("/api/auth/me").status_code == 401


def test_deactivating_or_resetting_ends_every_session(app: FastAPI, client: TestClient) -> None:
    _owner(app)
    _login(client)
    with app.state.session_factory() as db:
        service.reset_password(db, username="ramesh", password="a-new-password", now=app.state.clock(), scrypt_n=2**10)
    assert client.get("/api/auth/me").status_code == 401
    assert _login(client).status_code == 401
    assert _login(client, "ramesh", "a-new-password").status_code == 200
    with app.state.session_factory() as db:
        service.set_active(db, username="ramesh", active=False, now=app.state.clock())
    assert client.get("/api/auth/me").status_code == 401
    actions = [e.action for e in _events(app, "user.deactivated") + _events(app, "user.password_reset")]
    assert sorted(actions) == ["user.deactivated", "user.password_reset"]


# Users -----------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("username", "password", "code"),
    [
        ("ab", PASSWORD, "USERNAME_INVALID"),
        ("has space", PASSWORD, "USERNAME_INVALID"),
        ("-dash", PASSWORD, "USERNAME_INVALID"),
        ("ramesh2", "short", "PASSWORD_TOO_WEAK"),
        ("ramesh2", "        ", "PASSWORD_TOO_WEAK"),
        ("ramesh2", "x" * 129, "PASSWORD_TOO_WEAK"),
        ("RAMESH", PASSWORD, "USERNAME_TAKEN"),
    ],
)
def test_user_rules(app: FastAPI, username: str, password: str, code: str) -> None:
    _owner(app)
    with app.state.session_factory() as db, pytest.raises(Exception) as caught:
        service.create_user(db, shop_id=1, username=username, password=password, now=app.state.clock(), scrypt_n=2**10)
    assert getattr(caught.value, "code", None) == code
    with app.state.session_factory() as db:
        assert db.scalar(select(text("count(*)")).select_from(User)) == 1


def test_a_user_needs_an_existing_shop(app: FastAPI) -> None:
    with app.state.session_factory() as db, pytest.raises(Exception) as caught:
        service.create_user(db, shop_id=99, username="ghost", password=PASSWORD, now=app.state.clock(), scrypt_n=2**10)
    assert caught.value.code == "SHOP_NOT_FOUND"  # type: ignore[attr-defined]


# The owner script ------------------------------------------------------------------------------


def _script(monkeypatch: pytest.MonkeyPatch, settings: Settings, *argv: str, stdin: str = "") -> int:
    monkeypatch.setattr("sys.stdin", io.StringIO(stdin))
    return manage_users.run(list(argv), settings)


def test_the_script_creates_owners_and_shops_and_never_prints_secrets(
    app: FastAPI, client: TestClient, migrated_settings: Settings, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert _script(monkeypatch, migrated_settings, "create-owner", "--shop-id", "1", "--username", "ramesh",
                   "--password-stdin", stdin=PASSWORD + "\n") == 0
    assert _script(monkeypatch, migrated_settings, "create-shop", "--shop-name", " Lakshmi  Stores ", "--username",
                   "lakshmi", "--password-stdin", stdin="another-password\n") == 0
    assert _script(monkeypatch, migrated_settings, "list") == 0
    out = capsys.readouterr().out
    assert "Created shop 2 ('Lakshmi Stores') with owner 'lakshmi'." in out
    assert "lakshmi\tshop 2 (Lakshmi Stores)\tactive" in out
    assert PASSWORD not in out and "scrypt$" not in out
    me = _login(client, "lakshmi", "another-password").json()
    assert (me["shop_id"], me["shop_name"]) == (2, "Lakshmi Stores")
    assert [e.shop_id for e in _events(app, "shop.created")] == [2]


def test_the_script_refuses_bad_input_and_changes_nothing(
    app: FastAPI, migrated_settings: Settings, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _script(monkeypatch, migrated_settings, "create-owner", "--shop-id", "1", "--username", "ramesh",
                   "--password-stdin", stdin="short\n") == 1
    assert "PASSWORD_TOO_WEAK" in capsys.readouterr().err
    assert _script(monkeypatch, migrated_settings, "reset-password", "--username", "nobody", "--password-stdin",
                   stdin=PASSWORD + "\n") == 1
    with app.state.session_factory() as db:
        assert db.scalars(select(User)).all() == []


def test_the_script_asks_to_migrate_first(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.conftest import make_settings

    assert _script(monkeypatch, make_settings(tmp_path), "list") == 2


# Lockout under concurrency, bounded memory, malformed usernames (Module 4 corrections) ----------


def _burst(app: FastAPI, attempts: list[tuple[str, str]]) -> list[str]:
    """Send every login at the same moment (one client per thread); returns each outcome code."""
    barrier = threading.Barrier(len(attempts))
    codes: list[str] = []
    lock = threading.Lock()

    def attempt(username: str, password: str) -> None:
        with TestClient(app) as c:
            barrier.wait()
            r = _login(c, username, password)
            with lock:
                codes.append("OK" if r.status_code == 200 else r.json()["error"]["code"])

    threads = [threading.Thread(target=attempt, args=a) for a in attempts]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return codes


def test_simultaneous_wrong_passwords_are_capped_at_the_limit(app: FastAPI, client: TestClient) -> None:
    _owner(app)
    codes = _burst(app, [("ramesh", f"wrong-{i}") for i in range(20)])
    # Exactly five FAILED attempts were evaluated; the other fifteen were refused without a hash.
    assert sorted(codes) == ["LOGIN_FAILED"] * 5 + ["LOGIN_LOCKED"] * 15
    assert _login(client).status_code == 429  # locked, even with the right password
    # Five failures and ONE "locked" event (not one per refused attempt).
    reasons = [e.after["reason"] for e in _events(app, "auth.login_failed")]  # type: ignore[index]
    assert sorted(reasons) == ["locked"] + ["wrong_password"] * 5
    assert app.state.login_throttle.in_progress("ramesh") == 0


def test_simultaneous_correct_logins_all_succeed(app: FastAPI, client: TestClient) -> None:
    _owner(app)
    codes = _burst(app, [("ramesh", PASSWORD)] * 10)  # twice the failure limit, all at once
    assert codes == ["OK"] * 10
    with app.state.session_factory() as db:
        assert db.scalar(text("SELECT count(DISTINCT token_hash) FROM sessions")) == 10
    assert len(_events(app, "auth.login")) == 10 and _events(app, "auth.login_failed") == []
    assert app.state.login_throttle.tracked() == 0 and app.state.login_throttle.in_progress("ramesh") == 0


def test_a_mixed_burst_counts_only_failures_and_never_exceeds_five(app: FastAPI, client: TestClient) -> None:
    _owner(app)
    codes = _burst(app, [("ramesh", f"wrong-{i}") for i in range(12)] + [("ramesh", PASSWORD)] * 8)
    # The order is up to the scheduler, so check what must hold for EVERY order:
    assert len(codes) == 20 and set(codes) <= {"OK", "LOGIN_FAILED", "LOGIN_LOCKED"}
    failed, ok = codes.count("LOGIN_FAILED"), codes.count("OK")
    if ok == 0:
        # No success at all: the five checks admitted first were all wrong, so exactly five
        # failures were recorded and everything else (correct passwords too) was refused.
        assert failed == 5
    # Successes only ever clear failures, so at most five failures can precede each success
    # and five more the end of the burst.
    assert failed <= 5 * (ok + 1)
    # Each evaluated wrong password is audited once; each lockout adds one "locked" event.
    reasons = [e.after["reason"] for e in _events(app, "auth.login_failed")]  # type: ignore[index]
    assert reasons.count("wrong_password") == failed and len(_events(app, "auth.login")) == ok
    throttle = app.state.login_throttle
    assert throttle.in_progress("ramesh") == 0
    assert len(throttle._failures.get("ramesh", ())) <= 5


def test_successes_never_count_toward_the_lockout(app: FastAPI, client: TestClient) -> None:
    _owner(app)
    for _ in range(4):
        assert _login(client, "ramesh", "wrong-password").status_code == 401
    for _ in range(10):  # many successes after four failures: none is refused
        assert _login(client).status_code == 200
    for _ in range(4):
        assert _login(client, "ramesh", "wrong-password").status_code == 401
    assert _login(client).status_code == 200  # the successes cleared the earlier failures


def test_the_throttle_protocol_waits_instead_of_refusing() -> None:
    from datetime import UTC, datetime, timedelta

    from app.modules.auth.throttle import LoginThrottle

    now = datetime(2026, 11, 28, 6, 0, tzinfo=UTC)
    throttle = LoginThrottle(5, timedelta(minutes=15))
    for _ in range(5):
        assert throttle.begin("ramesh", now)  # five checks in progress, no failure yet
    admitted: list[bool] = []
    waiter = threading.Thread(target=lambda: admitted.append(throttle.begin("ramesh", now)))
    waiter.start()
    waiter.join(timeout=0.3)
    assert waiter.is_alive()  # the sixth waits; it is not refused
    throttle.finish("ramesh", now, succeeded=True)  # one success: the sixth is admitted
    waiter.join(timeout=5)
    assert admitted == [True]
    for _ in range(5):
        throttle.finish("ramesh", now, succeeded=False)  # five failures recorded
    assert throttle.begin("ramesh", now) is False  # now locked, decided by failures alone
    assert throttle.in_progress("ramesh") == 0


def test_an_unexpected_error_during_login_counts_as_a_failure(
    app: FastAPI, client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _owner(app)

    def broken(*_args: object, **_kwargs: object) -> bool:
        raise RuntimeError("hash backend unavailable")

    monkeypatch.setattr(service, "verify_password", broken)
    with pytest.raises(RuntimeError):
        _login(client)
    throttle = app.state.login_throttle
    assert len(throttle._failures["ramesh"]) == 1 and throttle.in_progress("ramesh") == 0


@pytest.mark.parametrize("username", ["x", "has space", "-dash", "a" * 33, "ramesh" * 1000, "名前名前"])
def test_impossible_usernames_are_refused_without_lockout_or_audit(
    app: FastAPI, client: TestClient, username: str
) -> None:
    response = _login(client, username, "anything")
    assert response.status_code == 401 and response.json()["error"]["code"] == "LOGIN_FAILED"
    assert username not in response.text
    assert app.state.login_throttle.tracked() == 0
    assert _events(app, "auth.login_failed") == []


def test_expired_lockout_entries_are_swept_and_memory_is_capped() -> None:
    from datetime import UTC, datetime, timedelta

    from app.modules.auth.throttle import LoginThrottle

    start = datetime(2026, 11, 28, 6, 0, tzinfo=UTC)
    throttle = LoginThrottle(5, timedelta(minutes=15), max_keys=100)

    def fail(key: str, when: datetime) -> bool:
        if not throttle.begin(key, when):
            return False
        throttle.finish(key, when, succeeded=False)
        return True

    for i in range(300):  # many distinct usernames: never more than max_keys tracked
        assert fail(f"user{i}", start)
    assert throttle.tracked() == 100
    later = start + timedelta(minutes=16)  # every failure left the window: the next call sweeps them all
    assert fail("fresh", later)
    assert throttle.tracked() == 1
    # Each username keeps at most `limit` failures; refused attempts are not stored.
    results = [fail("busy", later) for _ in range(50)]
    assert results == [True] * 5 + [False] * 45
    assert len(throttle._failures["busy"]) == 5
    assert throttle.first_refusal("busy") and not throttle.first_refusal("busy")


# Production configuration (Module 4 corrections) -----------------------------------------------


def test_production_refuses_to_start_with_an_insecure_cookie(tmp_path: Path) -> None:
    from pydantic import ValidationError

    from app.main import create_app
    from tests.conftest import make_settings

    with pytest.raises(ValidationError, match="AUTH_COOKIE_SECURE=true"):
        make_settings(tmp_path, app_env="production", cors_origins="https://shop.example")
    with pytest.raises(ValidationError, match="https:// CORS_ORIGINS"):
        make_settings(tmp_path, app_env=" Production ", auth_cookie_secure=True, cors_origins="http://shop.example")
    ok = make_settings(tmp_path, app_env="production", auth_cookie_secure=True, cors_origins="https://shop.example")
    assert ok.is_production and create_app(ok).state.settings.auth_cookie_secure
    # Local development keeps plain HTTP working, as before.
    dev = make_settings(tmp_path)
    assert not dev.is_production and not dev.auth_cookie_secure


def test_an_https_origin_without_a_secure_cookie_is_warned_about(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    from app.main import warn_if_cookie_insecure
    from tests.conftest import make_settings

    assert not warn_if_cookie_insecure(make_settings(tmp_path))
    with caplog.at_level("WARNING", logger="dukaansaathi"):
        assert warn_if_cookie_insecure(make_settings(tmp_path, cors_origins="https://shop.example"))
    assert "AUTH_COOKIE_SECURE" in caplog.text
    assert not warn_if_cookie_insecure(make_settings(tmp_path, cors_origins="https://shop.example",
                                                     auth_cookie_secure=True))


def test_a_secure_cookie_is_marked_secure(tmp_path: Path) -> None:
    from app.main import create_app
    from tests.api import owner_session
    from tests.conftest import alembic_config, make_settings
    from alembic import command

    settings = make_settings(tmp_path, auth_cookie_secure=True)
    command.upgrade(alembic_config(settings.database_url), "head")
    app = create_app(settings)
    with TestClient(app, base_url="https://testserver") as c:
        owner_session(app, 1)
        cookie = _login(c, "owner1", "test-owner-password").headers["set-cookie"].lower()
    assert "; secure" in cookie and "httponly" in cookie and "samesite=lax" in cookie


# Shop creation: duplicates and atomicity (Module 4 corrections) --------------------------------


def _counts(app: FastAPI) -> tuple[int, int, int]:
    with app.state.session_factory() as db:
        return (
            db.scalar(text("SELECT count(*) FROM shops")),
            db.scalar(text("SELECT count(*) FROM users")),
            db.scalar(text("SELECT count(*) FROM audit_events")),
        )  # type: ignore[return-value]


def test_the_script_refuses_a_duplicate_shop_unless_overridden(
    app: FastAPI, migrated_settings: Settings, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    args = ("create-shop", "--password-stdin", "--shop-name")
    assert _script(monkeypatch, migrated_settings, *args, "Lakshmi Stores", "--username", "lakshmi",
                   stdin=PASSWORD + "\n") == 0
    before = _counts(app)
    # Same name, different case and spacing: refused, nothing written.
    assert _script(monkeypatch, migrated_settings, *args, "  lakshmi   STORES ", "--username", "lakshmi2",
                   stdin=PASSWORD + "\n") == 1
    assert "SHOP_NAME_TAKEN" in capsys.readouterr().err
    assert _counts(app) == before
    # The explicit override creates the second shop and its owner.
    assert _script(monkeypatch, migrated_settings, *args, "Lakshmi Stores", "--username", "lakshmi2",
                   "--allow-duplicate-name", stdin=PASSWORD + "\n") == 0
    with app.state.session_factory() as db:
        assert db.execute(text("SELECT id, name FROM shops ORDER BY id")).all() == [
            (1, "My Shop"), (2, "Lakshmi Stores"), (3, "Lakshmi Stores")]


@pytest.mark.parametrize(
    ("username", "password", "code"),
    [("ramesh", PASSWORD, "USERNAME_TAKEN"), ("newowner", "short", "PASSWORD_TOO_WEAK"),
     ("x", PASSWORD, "USERNAME_INVALID")],
)
def test_a_failed_shop_creation_saves_neither_shop_nor_owner(
    app: FastAPI, username: str, password: str, code: str
) -> None:
    _owner(app)
    before = _counts(app)
    with app.state.session_factory() as db, pytest.raises(Exception) as caught:
        service.create_shop_with_owner(db, shop_name="New Shop", username=username, password=password,
                                       now=app.state.clock(), scrypt_n=2**10)
    assert getattr(caught.value, "code", None) == code
    assert _counts(app) == before


def test_a_failure_after_the_shop_insert_rolls_everything_back(app: FastAPI, monkeypatch: pytest.MonkeyPatch) -> None:
    before = _counts(app)

    def broken(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("owner insert failed")

    monkeypatch.setattr(service, "create_user", broken)
    with app.state.session_factory() as db, pytest.raises(RuntimeError):
        service.create_shop_with_owner(db, shop_name="Half Shop", username="halfowner", password=PASSWORD,
                                       now=app.state.clock(), scrypt_n=2**10)
    assert _counts(app) == before  # no shop, no owner, no shop.created event


def test_password_stdin_at_a_terminal_warns_that_typing_is_visible(
    migrated_settings: Settings, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    class Tty(io.StringIO):
        def isatty(self) -> bool:
            return True

    monkeypatch.setattr("sys.stdin", Tty(PASSWORD + "\n"))
    assert manage_users.run(["create-owner", "--shop-id", "1", "--username", "ramesh", "--password-stdin"],
                            migrated_settings) == 0
    err = capsys.readouterr().err
    assert "does not hide typing" in err and PASSWORD not in err


# Shop names under concurrency: the database guarantee (migration 0013) ------------------------


def _create_shop(app: FastAPI, name: str, username: str, allow: bool = False) -> str:
    try:
        with app.state.session_factory() as db:
            service.create_shop_with_owner(db, shop_name=name, username=username, password=PASSWORD,
                                           now=app.state.clock(), scrypt_n=2**10, allow_duplicate_name=allow)
        return "OK"
    except Exception as exc:  # noqa: BLE001 - the outcome code is what the test compares
        return getattr(exc, "code", type(exc).__name__)


def _simultaneously(*calls: Any) -> list[str]:
    barrier = threading.Barrier(len(calls))
    out: list[str] = []
    lock = threading.Lock()

    def run(call: Any) -> None:
        barrier.wait()
        result = call()
        with lock:
            out.append(result)

    threads = [threading.Thread(target=run, args=(c,)) for c in calls]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return sorted(out)


def test_simultaneous_create_shop_calls_with_one_name_make_one_shop(app: FastAPI) -> None:
    before = _counts(app)
    names = ["Lakshmi Stores", "lakshmi stores", "  LAKSHMI   Stores ", "Lakshmi  stores"]
    outcomes = _simultaneously(*[lambda n=n, i=i: _create_shop(app, n, f"owner{i}x") for i, n in enumerate(names)])
    assert outcomes == ["OK", "SHOP_NAME_TAKEN", "SHOP_NAME_TAKEN", "SHOP_NAME_TAKEN"]
    shops, users, _events_count = _counts(app)
    assert (shops, users) == (before[0] + 1, before[1] + 1)
    with app.state.session_factory() as db:
        assert db.execute(text("SELECT name_key FROM shop_name_keys WHERE name_key = 'lakshmi stores'")).all() == [
            ("lakshmi stores",)]


def test_the_database_refuses_a_duplicate_even_when_the_lookup_misses(
    app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert _create_shop(app, "Ganesh Kirana", "ganesh") == "OK"
    before = _counts(app)
    # Simulate the race: the early lookup sees nothing (as if the other command had not committed).
    monkeypatch.setattr(service, "_claimed", lambda _db, _key: None)
    assert _create_shop(app, "ganesh  KIRANA", "ganesh2") == "SHOP_NAME_TAKEN"
    assert _counts(app) == before  # no shop, no owner, no audit event: the whole transaction rolled back
    # And the constraint itself, with no application code at all:
    from sqlalchemy.exc import IntegrityError

    with app.state.engine.begin() as conn, pytest.raises(IntegrityError):
        conn.execute(text("INSERT INTO shop_name_keys (name_key, shop_id, created_at) "
                          "VALUES ('ganesh kirana', 1, '2026-12-10 00:00:00')"))


def test_the_override_still_works_concurrently_and_never_frees_the_name(app: FastAPI) -> None:
    assert _create_shop(app, "Sri Balaji", "balaji") == "OK"
    outcomes = _simultaneously(lambda: _create_shop(app, "Sri Balaji", "balaji2", allow=True),
                               lambda: _create_shop(app, "Sri Balaji", "balaji3", allow=True))
    assert outcomes == ["OK", "OK"]  # an explicit override is honoured, even at the same moment
    with app.state.session_factory() as db:
        assert db.scalar(text("SELECT count(*) FROM shops WHERE name = 'Sri Balaji'")) == 3
        assert db.scalar(text("SELECT count(*) FROM shop_name_keys WHERE name_key = 'sri balaji'")) == 1
    assert _create_shop(app, "sri balaji", "balaji4") == "SHOP_NAME_TAKEN"
    # An override on a FREE name claims it, so a later run without the override is still refused.
    assert _create_shop(app, "Durga Stores", "durga", allow=True) == "OK"
    assert _create_shop(app, "Durga Stores", "durga2") == "SHOP_NAME_TAKEN"


def test_two_create_shop_commands_run_at_once_make_one_shop(migrated_settings: Settings, tmp_path: Path) -> None:
    import os
    import subprocess
    import sys

    backend = Path(__file__).resolve().parents[1]
    env = {**os.environ, "DATABASE_URL": migrated_settings.database_url, "AUTH_SCRYPT_N": str(2**10),
           "APP_ENV": "development", "PYTHONPATH": str(backend)}
    command = [sys.executable, str(backend / "scripts" / "manage_users.py"), "create-shop",
               "--shop-name", "Twin Stores", "--password-stdin", "--username"]
    procs = [subprocess.Popen([*command, f"twin{i}"], cwd=tmp_path, env=env, stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for i in range(2)]
    results = [p.communicate(PASSWORD + "\n", timeout=60) for p in procs]
    codes = sorted(p.returncode for p in procs)
    assert codes == [0, 1], results
    assert any("SHOP_NAME_TAKEN" in err for _out, err in results)
    engine = __import__("app.core.db", fromlist=["create_db_engine"]).create_db_engine(migrated_settings.database_url)
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM shops WHERE name = 'Twin Stores'")).scalar_one() == 1
    engine.dispose()


# Username normalization: one lockout bucket per canonical username (final verification) -------


VARIANTS = ["ramesh", "Ramesh", "RAMESH", "  ramesh ", "ramesh\t", " Ramesh ", "RAMESH　", "ramesh\n"]


def test_accepted_spellings_of_a_username_share_one_lockout_bucket(app: FastAPI, client: TestClient) -> None:
    _owner(app)
    assert _login(client, VARIANTS[1]).status_code == 200  # any accepted spelling signs in
    for variant in VARIANTS[2:7]:  # five failures, each with a different spelling
        assert _login(client, variant, "wrong-password").status_code == 401
    throttle = app.state.login_throttle
    assert list(throttle._failures) == ["ramesh"]  # one bucket, the canonical name
    for variant in VARIANTS:  # every spelling is now locked, even with the right password
        assert _login(client, variant).status_code == 429, repr(variant)
    reasons = [e.after["reason"] for e in _events(app, "auth.login_failed")]  # type: ignore[index]
    assert reasons == ["wrong_password"] * 5 + ["locked"]


@pytest.mark.parametrize("lookalike", [
    "ｒａｍｅｓｈ",  # full-width letters
    "ram​esh",  # a zero-width space inside
    "rаmesh",  # Cyrillic "а"
    "ra mesh",  # a space inside
])
def test_lookalike_usernames_never_create_a_bucket_or_unlock_anything(
    app: FastAPI, client: TestClient, lookalike: str
) -> None:
    _owner(app)
    for _ in range(5):
        _login(client, "ramesh", "wrong-password")
    for _ in range(3):  # cannot be used to try passwords for the locked user, nor to fill memory
        assert _login(client, lookalike, PASSWORD).json()["error"]["code"] == "LOGIN_FAILED"
    throttle = app.state.login_throttle
    assert list(throttle._failures) == ["ramesh"]
    assert _login(client, "ramesh").status_code == 429


def test_usernames_are_stored_in_the_same_canonical_form(app: FastAPI, client: TestClient) -> None:
    _owner(app, "  Sita.Devi ")
    with app.state.session_factory() as db:
        assert db.scalar(select(User.username)) == "sita.devi"
    assert _login(client, "SITA.DEVI").json()["username"] == "sita.devi"


def test_two_engines_racing_past_the_lookup_still_make_one_shop(app: FastAPI, monkeypatch: pytest.MonkeyPatch) -> None:
    """Two separate engines (separate SQLite connections, as two processes would have), both told
    the name is free, insert at the same moment: only the database constraint can stop the second."""
    from app.core.db import create_db_engine, create_session_factory

    monkeypatch.setattr(service, "_claimed", lambda _db, _key: None)
    engines = [create_db_engine(app.state.settings.database_url) for _ in range(2)]
    before = _counts(app)

    def create(i: int) -> str:
        try:
            with create_session_factory(engines[i])() as db:
                service.create_shop_with_owner(db, shop_name=["Om Stores", " om   STORES"][i], username=f"om{i}xx",
                                               password=PASSWORD, now=app.state.clock(), scrypt_n=2**10)
            return "OK"
        except Exception as exc:  # noqa: BLE001
            return getattr(exc, "code", type(exc).__name__)

    try:
        outcomes = _simultaneously(lambda: create(0), lambda: create(1))
    finally:
        for e in engines:
            e.dispose()
    assert outcomes == ["OK", "SHOP_NAME_TAKEN"]
    shops, users, events = _counts(app)
    assert (shops, users) == (before[0] + 1, before[1] + 1)
    with app.state.session_factory() as db:
        # Exactly one shop.created and one user.created event: the loser left no partial audit record.
        assert db.scalar(text("SELECT count(*) FROM audit_events WHERE action = 'shop.created'")) == 1
        assert db.scalar(text("SELECT count(*) FROM shops s LEFT JOIN users u ON u.shop_id = s.id "
                              "WHERE u.id IS NULL AND s.id > 1")) == 0  # no orphan shop
