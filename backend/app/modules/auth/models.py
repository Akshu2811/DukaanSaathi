"""Users and their server-side sessions (Round 3, Module 4, migration 0011).

A user belongs to exactly one shop. A session row stores only the SHA-256 of its token; the
token itself exists only in the user's HttpOnly cookie. Sessions are revoked (``revoked_at``),
never deleted, so the audit trail can refer to them.
"""

from datetime import datetime

from sqlalchemy import Boolean, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, UTCDateTime


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id"))
    # Lowercase; unique across all shops, so a login names exactly one shop.
    username: Mapped[str] = mapped_column(String(32), unique=True)
    # scrypt$n$r$p$salt$hash (see passwords.py). Never returned by any endpoint.
    password_hash: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime())


class AuthSession(Base):
    __tablename__ = "sessions"
    __table_args__ = (Index("ix_sessions_user_id", "user_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # SHA-256 (hex) of the cookie token.
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime())
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime())
    revoked_at: Mapped[datetime | None] = mapped_column(UTCDateTime())


class ShopNameKey(Base):
    """One row per claimed shop name (migration 0013): the database's guarantee that two shops are
    never created with the same name by accident, even by two commands running at once.

    ``name_key`` is the normalized name (spacing collapsed, case folded) and the primary key, so a
    second insert of the same key fails inside the database. A shop created with the explicit
    ``--allow-duplicate-name`` override does not claim a name that is already claimed.
    """

    __tablename__ = "shop_name_keys"

    name_key: Mapped[str] = mapped_column(String(100), primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id"), unique=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime())
