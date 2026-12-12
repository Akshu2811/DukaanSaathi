"""Users, sessions and login. Every write is audited in the same transaction.

Login answers an unknown username, a wrong password and an inactive user with the same error,
and checks a password hash in every case, so the response does not reveal which one it was.
"""

import hashlib
import re
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import lru_cache

from sqlalchemy import insert, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, DomainError, NotFoundError
from app.modules.audit import service as audit
from app.modules.auth.models import AuthSession, ShopNameKey, User
from app.modules.auth.passwords import hash_password, password_problem, verify_password
from app.modules.auth.throttle import LoginThrottle
from app.modules.shops.models import Shop

USERNAME = re.compile(r"^[a-z0-9][a-z0-9._-]{2,31}$")
# Longer typed input is refused before it is even normalized (bounded work and memory).
MAX_USERNAME_INPUT = 64


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def normalize_username(raw: str) -> str:
    return raw.strip().lower()


@lru_cache
def _dummy_hash(n: int) -> str:
    # Checked when the username is unknown, so that case costs the same time as a real check.
    return hash_password(secrets.token_urlsafe(16), n=n)


class LoginFailed(DomainError):
    status_code = 401


def _check_new_password(password: str) -> None:
    problem = password_problem(password)
    if problem is not None:
        raise DomainError("PASSWORD_TOO_WEAK", f"The password must have {problem}.")


def create_user(
    db: Session, *, shop_id: int, username: str, password: str, now: datetime, scrypt_n: int, commit: bool = True
) -> User:
    name = normalize_username(username)
    if not USERNAME.match(name):
        raise DomainError(
            "USERNAME_INVALID",
            "A username is 3-32 characters: letters, digits, '.', '_' or '-', starting with a letter or digit.",
        )
    if db.get(Shop, shop_id) is None:
        raise NotFoundError("SHOP_NOT_FOUND", f"Shop {shop_id} does not exist.")
    if db.scalar(select(User.id).where(User.username == name)) is not None:
        raise ConflictError("USERNAME_TAKEN", "That username is already used.")
    _check_new_password(password)
    user = User(shop_id=shop_id, username=name, password_hash=hash_password(password, n=scrypt_n), is_active=True, created_at=now)
    db.add(user)
    try:
        db.flush()
    except IntegrityError as exc:  # a concurrent create with the same username
        db.rollback()
        raise ConflictError("USERNAME_TAKEN", "That username is already used.") from exc
    audit.record(db, shop_id=shop_id, action="user.created", entity_type="user", entity_id=user.id, now=now,
                 after={"username": name, "is_active": True})
    if commit:
        db.commit()
    return user


def shop_name_key(name: str) -> str:
    """Spacing collapsed, case folded: "  lakshmi   STORES " and "Lakshmi Stores" are one name.
    (Migration 0013 uses the same rule for its backfill.)"""
    return " ".join(name.split()).casefold()


def _name_taken(shop_id: int, shop_name: str) -> ConflictError:
    return ConflictError(
        "SHOP_NAME_TAKEN",
        f"Shop {shop_id} is already called '{shop_name}'. Use --allow-duplicate-name "
        "only if a second shop with this name is really wanted.",
        details={"shop_id": shop_id},
    )


def _claimed(db: Session, key: str) -> ShopNameKey | None:
    """The friendly early check; the database constraint is the real guarantee."""
    return db.get(ShopNameKey, key)


def create_shop_with_owner(
    db: Session, *, shop_name: str, username: str, password: str, now: datetime, scrypt_n: int,
    allow_duplicate_name: bool = False,
) -> tuple[Shop, User]:
    """A new shop and its owner, in ONE transaction: both are saved, or neither.

    A shop whose name matches an existing shop's (ignoring case and spacing) is refused with
    SHOP_NAME_TAKEN unless ``allow_duplicate_name`` is set, so re-running the command does not
    create a second shop by accident. The guarantee is in the database (migration 0013): the shop's
    normalized name is inserted into ``shop_name_keys`` (primary key) in the same transaction, so of
    two commands running at once only one can commit. The lookup first only gives a clearer message.
    Every input check runs before anything is written.
    """
    name = " ".join(shop_name.split())
    if not name or len(name) > 100:
        raise DomainError("SHOP_NAME_REQUIRED", "A shop name of 1-100 characters is required.")
    owner_name = normalize_username(username)
    if not USERNAME.match(owner_name):
        raise DomainError(
            "USERNAME_INVALID",
            "A username is 3-32 characters: letters, digits, '.', '_' or '-', starting with a letter or digit.",
        )
    _check_new_password(password)
    key = shop_name_key(name)
    try:
        if db.scalar(select(User.id).where(User.username == owner_name)) is not None:
            raise ConflictError("USERNAME_TAKEN", "That username is already used.")
        claim = _claimed(db, key)
        if claim is not None and not allow_duplicate_name:
            existing = db.get(Shop, claim.shop_id)
            raise _name_taken(claim.shop_id, existing.name if existing else name)
        shop = Shop(name=name, created_at=now)
        db.add(shop)
        db.flush()
        if allow_duplicate_name:
            # The override never takes over a name another shop already claims, but it does claim a
            # free one, so a later run WITHOUT the override is still refused.
            db.execute(insert(ShopNameKey).prefix_with("OR IGNORE").values(name_key=key, shop_id=shop.id, created_at=now))
        else:
            db.add(ShopNameKey(name_key=key, shop_id=shop.id, created_at=now))
            try:
                db.flush()
            except IntegrityError as exc:  # another command claimed the name since the lookup
                db.rollback()
                winner = db.get(ShopNameKey, key)
                raise _name_taken(winner.shop_id if winner else 0, name) from exc
        audit.record(db, shop_id=shop.id, action="shop.created", entity_type="shop", entity_id=shop.id, now=now,
                     after={"name": name})
        user = create_user(db, shop_id=shop.id, username=owner_name, password=password, now=now,
                           scrypt_n=scrypt_n, commit=False)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return shop, user


def _user_named(db: Session, username: str) -> User:
    user = db.scalar(select(User).where(User.username == normalize_username(username)))
    if user is None:
        raise NotFoundError("USER_NOT_FOUND", "No user has that username.")
    return user


def _revoke_all(db: Session, user_id: int, now: datetime) -> int:
    result = db.execute(
        update(AuthSession)
        .where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    return result.rowcount or 0


def reset_password(db: Session, *, username: str, password: str, now: datetime, scrypt_n: int) -> User:
    user = _user_named(db, username)
    _check_new_password(password)
    user.password_hash = hash_password(password, n=scrypt_n)
    revoked = _revoke_all(db, user.id, now)
    audit.record(db, shop_id=user.shop_id, action="user.password_reset", entity_type="user", entity_id=user.id,
                 now=now, after={"sessions_revoked": revoked})
    db.commit()
    return user


def set_active(db: Session, *, username: str, active: bool, now: datetime) -> User:
    user = _user_named(db, username)
    if user.is_active == active:
        return user
    user.is_active = active
    revoked = _revoke_all(db, user.id, now) if not active else 0
    audit.record(db, shop_id=user.shop_id, action="user.activated" if active else "user.deactivated",
                 entity_type="user", entity_id=user.id, now=now,
                 before={"is_active": not active}, after={"is_active": active, "sessions_revoked": revoked})
    db.commit()
    return user


@dataclass(frozen=True)
class LoginResult:
    user: User
    token: str
    expires_at: datetime


def _fail(db: Session, now: datetime, user: User | None, reason: str) -> LoginFailed:
    # The failure itself is audited and committed; the attempted password never is.
    audit.record(db, shop_id=user.shop_id if user else None, action="auth.login_failed", entity_type="user",
                 entity_id=user.id if user else None, now=now, after={"reason": reason})
    db.commit()
    return LoginFailed("LOGIN_FAILED", "Wrong username or password.")


def login(
    db: Session, *, username: str, password: str, now: datetime, scrypt_n: int, session_hours: int,
    throttle: LoginThrottle,
) -> LoginResult:
    # A username that cannot exist (wrong format, or absurdly long) is refused at once: no
    # lockout entry, no audit row and no hash. The format rules are public, so answering such a
    # name quickly reveals nothing about which usernames exist.
    name = normalize_username(username) if len(username) <= MAX_USERNAME_INPUT else ""
    if not USERNAME.match(name):
        db.rollback()
        raise LoginFailed("LOGIN_FAILED", "Wrong username or password.")
    # Admit the attempt (it may wait while earlier attempts for this username are being checked);
    # only recorded FAILURES lock a username (see throttle.py). Nothing here holds a database
    # transaction yet, so a waiting attempt blocks no one else.
    if not throttle.begin(name, now):
        if throttle.first_refusal(name):  # one audit event per lockout, not one per refused try
            _fail(db, now, db.scalar(select(User).where(User.username == name)), "locked")
        else:
            db.rollback()
        raise DomainError("LOGIN_LOCKED", "Too many failed logins. Try again later.", status_code=429)
    succeeded = False
    try:
        user = db.scalar(select(User).where(User.username == name))
        stored_hash = user.password_hash if user else _dummy_hash(scrypt_n)
        db.rollback()  # end the read transaction (and its write lock) before the slow hash
        if len(password) > 1024:
            password = password[:1024]  # bounded work; such a password can never match (max 128)
        ok = verify_password(password, stored_hash)
        if user is None or not ok or not user.is_active:
            reason = "unknown_user" if user is None else ("wrong_password" if not ok else "inactive_user")
            raise _fail(db, now, user, reason)
        token = secrets.token_urlsafe(32)
        expires_at = now + timedelta(hours=session_hours)
        session = AuthSession(token_hash=token_hash(token), user_id=user.id, created_at=now, expires_at=expires_at)
        db.add(session)
        db.flush()
        audit.record(db, shop_id=user.shop_id, action="auth.login", entity_type="user", entity_id=user.id, now=now,
                     actor_user_id=user.id, after={"session_id": session.id})
        db.commit()
        succeeded = True
        return LoginResult(user=user, token=token, expires_at=expires_at)
    finally:
        # A wrong password, an unknown or inactive user, and any unexpected error count as a
        # failure (fail closed); only a committed session is a success.
        throttle.finish(name, now, succeeded=succeeded)


def current(db: Session, token: str, now: datetime) -> tuple[User, AuthSession] | None:
    """The live session for a cookie token: not revoked, not expired, its user still active."""
    row = db.execute(
        select(User, AuthSession)
        .join(AuthSession, AuthSession.user_id == User.id)
        .where(AuthSession.token_hash == token_hash(token), AuthSession.revoked_at.is_(None))
    ).first()
    if row is None:
        return None
    user, session = row
    if session.expires_at <= now or not user.is_active:
        return None
    return user, session


def logout(db: Session, token: str, now: datetime) -> bool:
    found = current(db, token, now)
    if found is None:
        db.rollback()
        return False
    user, session = found
    session.revoked_at = now
    audit.record(db, shop_id=user.shop_id, action="auth.logout", entity_type="user", entity_id=user.id, now=now,
                 actor_user_id=user.id, after={"session_id": session.id})
    db.commit()
    return True

