"""The shop's product catalogue (Round 3 Module 1, migration 0006).

A product belongs to exactly one shop. Its name is unique in the shop by matching key
(case, spacing and punctuation ignored). Prices are integer paise per unit; quantities
(stock, thresholds) are integer thousandths of the unit (app/core/quantity.py).

Products are edited in place (they are catalogue data, not financial records), and every
change is written to the audit log with the old and new values. Stock is never stored on
the product: it is the sum of the product's stock movements (modules/inventory).
"""

from datetime import datetime

from sqlalchemy import (
    BigInteger,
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

from app.core.db import Base, UTCDateTime

UNITS = ("piece", "packet", "kg", "g", "litre", "ml", "dozen", "bag", "bottle", "box")
# Units that are naturally counted in whole numbers (the default for whole_units_only).
WHOLE_UNITS = frozenset({"piece", "packet", "dozen", "bag", "bottle", "box"})


class Product(Base):
    __tablename__ = "products"
    __table_args__ = (
        UniqueConstraint("shop_id", "name_key"),
        # SQLite treats NULLs as distinct, so many products may have no SKU.
        UniqueConstraint("shop_id", "sku"),
        CheckConstraint(
            "unit IN ('piece', 'packet', 'kg', 'g', 'litre', 'ml', 'dozen', 'bag', 'bottle', 'box')",
            name="unit",
        ),
        CheckConstraint(
            "selling_price_paise IS NULL OR selling_price_paise >= 0", name="selling_price"
        ),
        CheckConstraint("cost_price_paise IS NULL OR cost_price_paise >= 0", name="cost_price"),
        CheckConstraint(
            "low_stock_threshold_milli IS NULL OR low_stock_threshold_milli >= 0",
            name="low_stock_threshold",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id"))
    name: Mapped[str] = mapped_column(String(80))
    name_key: Mapped[str] = mapped_column(String(160))
    sku: Mapped[str | None] = mapped_column(String(32))
    category: Mapped[str | None] = mapped_column(String(40))
    unit: Mapped[str] = mapped_column(String(16))
    whole_units_only: Mapped[bool] = mapped_column(Boolean)
    # Per unit. Optional: a shopkeeper may add a product before deciding its price.
    selling_price_paise: Mapped[int | None] = mapped_column(BigInteger)
    cost_price_paise: Mapped[int | None] = mapped_column(BigInteger)
    track_stock: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    low_stock_threshold_milli: Mapped[int | None] = mapped_column(BigInteger)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    created_at: Mapped[datetime] = mapped_column(UTCDateTime())
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime())

    aliases: Mapped[list["ProductAlias"]] = relationship(
        lazy="selectin", order_by="ProductAlias.id", back_populates="product"
    )

    @property
    def code(self) -> str:
        return f"P-{self.id:04d}"


class ProductAlias(Base):
    """Another name for a product, for example "మ్యాగీ" or "noodles" for "Maggi".

    Saved only after explicit confirmation. Since Day 2 (Shop-specific Memory) an alias another
    product already has is refused (products.service.alias_conflict). A database from before may
    still hold two products with one alias; a question or a sale that uses it then lists them and
    never picks one by itself.
    """

    __tablename__ = "product_aliases"
    __table_args__ = (
        UniqueConstraint("product_id", "normalized"),
        Index("ix_product_aliases_lookup", "shop_id", "normalized"),
        CheckConstraint(
            "script IN ('latin', 'telugu', 'devanagari', 'mixed', 'other')", name="script"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id"))
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    alias: Mapped[str] = mapped_column(String(80))
    normalized: Mapped[str] = mapped_column(String(160))
    script: Mapped[str] = mapped_column(String(16))
    language: Mapped[str | None] = mapped_column(String(8))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime())

    product: Mapped[Product] = relationship(back_populates="aliases")
