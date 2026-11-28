from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.clock import utc_now
from app.core.db import Base, UTCDateTime
from app.modules.customers.transliterate import is_latin


class Customer(Base):
    """A shop's customer. `id` never changes; ledger rows reference it.

    `first_name` / `last_name` are the canonical names in Latin script. Customers created
    before canonical names existed may still have Telugu or Hindi names; `name_needs_review`
    flags them until the shopkeeper confirms an English spelling.
    """

    __tablename__ = "customers"
    __table_args__ = (
        # SQLite treats NULLs as distinct, so many customers may have no mobile.
        UniqueConstraint("shop_id", "mobile"),
        Index("ix_customers_shop_name_keys", "shop_id", "first_name_key", "last_name_key"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id"))
    first_name: Mapped[str] = mapped_column(String(50))
    last_name: Mapped[str] = mapped_column(String(50))
    first_name_key: Mapped[str] = mapped_column(String(100))
    last_name_key: Mapped[str] = mapped_column(String(100))
    mobile: Mapped[str | None] = mapped_column(String(10))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)

    aliases: Mapped[list["CustomerAlias"]] = relationship(
        lazy="selectin", order_by="CustomerAlias.id", back_populates="customer"
    )

    @property
    def code(self) -> str:
        return f"C-{self.id:04d}"

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}"

    @property
    def name_needs_review(self) -> bool:
        return not (is_latin(self.first_name) and is_latin(self.last_name))


class CustomerAlias(Base):
    """A verified alternative spelling of a customer's first name or surname.

    Aliases are only created after the shopkeeper explicitly confirms them, and they never
    change the canonical name. Several customers may share an alias; identification then
    asks for more details instead of guessing.
    """

    __tablename__ = "customer_aliases"
    __table_args__ = (
        UniqueConstraint("customer_id", "name_part", "normalized"),
        Index("ix_customer_aliases_lookup", "shop_id", "name_part", "normalized"),
        CheckConstraint("name_part IN ('first', 'last')", name="name_part"),
        CheckConstraint(
            "script IN ('latin', 'telugu', 'devanagari', 'mixed', 'other')", name="script"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id"))
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"))
    name_part: Mapped[str] = mapped_column(String(8))
    alias: Mapped[str] = mapped_column(String(50))
    normalized: Mapped[str] = mapped_column(String(100))
    script: Mapped[str] = mapped_column(String(16))
    # en / te / hi, derived from the script; None for mixed or other scripts.
    language: Mapped[str | None] = mapped_column(String(8))
    verified_at: Mapped[datetime] = mapped_column(UTCDateTime())
    created_at: Mapped[datetime] = mapped_column(UTCDateTime())

    customer: Mapped[Customer] = relationship(back_populates="aliases")
