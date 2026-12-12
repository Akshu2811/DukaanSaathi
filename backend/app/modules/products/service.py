"""Product catalogue: create, edit, aliases, stock status and exact product resolution.

Every change is written to the audit log in the same transaction. Resolution follows the
customer rules: an exact normalized match on the name or a confirmed alias identifies a
product; several matches are listed, never picked; phonetic or transliteration similarity
only produces suggestions.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, DomainError, NotFoundError
from app.core.idempotency import commit_or_conflict
from app.core.quantity import require_whole_units
from app.modules.audit import service as audit
from app.modules.customers.transliterate import LANGUAGE_FOR_SCRIPT, detect_script, phonetic_key
from app.modules.inventory.stock import has_movements, stock_levels, stock_of
from app.modules.products.models import WHOLE_UNITS, Product, ProductAlias
from app.modules.products.normalize import (
    clean_category,
    normalize_sku,
    product_key,
    validate_product_name,
)
from app.modules.products.schemas import ProductCreate, ProductUpdate

SUGGESTION_LIMIT = 5
# The fields written to the audit log (never timestamps).
_AUDITED = (
    "name", "sku", "category", "unit", "whole_units_only", "selling_price_paise",
    "cost_price_paise", "track_stock", "low_stock_threshold_milli", "is_active",
)  # fmt: skip


def _snapshot(product: Product) -> dict[str, Any]:
    return {name: getattr(product, name) for name in _AUDITED}


def get_product(db: Session, shop_id: int, product_id: int) -> Product:
    product = db.scalar(select(Product).where(Product.shop_id == shop_id, Product.id == product_id))
    if product is None:
        raise NotFoundError(
            "PRODUCT_NOT_FOUND",
            f"Product {product_id} was not found.",
            details={"product_id": product_id},
        )
    return product


def _name_owner(db: Session, shop_id: int, key: str) -> Product | None:
    return db.scalar(select(Product).where(Product.shop_id == shop_id, Product.name_key == key))


def _sku_owner(db: Session, shop_id: int, sku: str) -> Product | None:
    return db.scalar(select(Product).where(Product.shop_id == shop_id, Product.sku == sku))


def _alias_owner(db: Session, shop_id: int, name_key: str, exclude_id: int | None) -> Product | None:
    """Another product (active or not) whose confirmed alias is this name, in either English
    number ("egg" / "eggs"), as resolve() would match it."""
    stmt = select(Product).where(
        Product.shop_id == shop_id,
        Product.id.in_(select(ProductAlias.product_id).where(
            ProductAlias.shop_id == shop_id, ProductAlias.normalized.in_(_match_keys(name_key))
        )),
    )
    if exclude_id is not None:
        stmt = stmt.where(Product.id != exclude_id)
    return db.scalar(stmt.order_by(Product.id))


def _check_unique(
    db: Session, shop_id: int, name_key: str, sku: str | None, *, exclude_id: int | None, name_changed: bool = True
) -> None:
    owner = _name_owner(db, shop_id, name_key)
    if owner is not None and owner.id != exclude_id:
        raise ConflictError(
            "PRODUCT_NAME_EXISTS",
            f"A product named {owner.name} already exists.",
            details={"product_id": owner.id},
        )
    # Day 2 (Shop-specific Memory): one name finds one product, so a new or changed name may not be
    # another product's confirmed alias. Checked only when the name changes, so an older database
    # that already has such a pair can still edit prices or stock settings.
    taken = _alias_owner(db, shop_id, name_key, exclude_id) if name_changed else None
    if taken is not None:
        raise ConflictError(
            "PRODUCT_NAME_IS_ALIAS",
            f"This name is already an alias of {taken.name}; one name must find one product.",
            details={"product_id": taken.id},
        )
    if sku is not None:
        owner = _sku_owner(db, shop_id, sku)
        if owner is not None and owner.id != exclude_id:
            raise ConflictError(
                "SKU_EXISTS", f"SKU {sku} is already used by {owner.name}.", details={"product_id": owner.id}
            )


def _check_threshold(threshold: int | None, whole: bool) -> None:
    if threshold is not None and whole:
        require_whole_units(threshold, field="low_stock_threshold_milli")


def create_product(db: Session, shop_id: int, body: ProductCreate, now: datetime) -> Product:
    name = validate_product_name(body.name)
    key = product_key(name)
    sku = normalize_sku(body.sku)
    whole = body.whole_units_only if body.whole_units_only is not None else body.unit in WHOLE_UNITS
    _check_threshold(body.low_stock_threshold_milli, whole)
    _check_unique(db, shop_id, key, sku, exclude_id=None)
    product = Product(
        shop_id=shop_id,
        name=name,
        name_key=key,
        sku=sku,
        category=clean_category(body.category),
        unit=body.unit,
        whole_units_only=whole,
        selling_price_paise=body.selling_price_paise,
        cost_price_paise=body.cost_price_paise,
        track_stock=body.track_stock,
        low_stock_threshold_milli=body.low_stock_threshold_milli,
        is_active=True,
        created_at=now,
        updated_at=now,
    )
    db.add(product)
    db.flush()
    audit.record(
        db, shop_id=shop_id, action="product.created", entity_type="product", entity_id=product.id,
        now=now, after=_snapshot(product),
    )
    commit_or_conflict(db)
    return product


def update_product(db: Session, shop_id: int, product_id: int, body: ProductUpdate, now: datetime) -> Product:
    product = get_product(db, shop_id, product_id)
    before = _snapshot(product)
    sent = body.model_fields_set
    values: dict[str, Any] = {}
    if "name" in sent:
        assert body.name is not None
        values["name"] = validate_product_name(body.name)
    if "sku" in sent:
        values["sku"] = normalize_sku(body.sku)
    if "category" in sent:
        values["category"] = clean_category(body.category)
    for name in ("unit", "whole_units_only", "selling_price_paise", "cost_price_paise",
                 "track_stock", "low_stock_threshold_milli", "is_active"):  # fmt: skip
        if name in sent:
            values[name] = getattr(body, name)

    unit = values.get("unit", product.unit)
    whole = values.get("whole_units_only", product.whole_units_only)
    if unit != product.unit and has_movements(db, shop_id, product.id):
        # Old movements were counted in the old unit; changing it would silently change them.
        raise DomainError(
            "UNIT_LOCKED",
            "The unit cannot change once the product has stock history. Create a new product instead.",
            details={"product_id": product.id, "unit": product.unit},
        )
    if whole and not product.whole_units_only:
        stock = stock_of(db, shop_id, product.id)
        if stock % 1000:
            raise DomainError(
                "STOCK_NOT_WHOLE",
                "The current stock is not a whole number of units. Adjust it first.",
                details={"stock_milli": stock},
            )
    _check_threshold(values.get("low_stock_threshold_milli", product.low_stock_threshold_milli), whole)
    name_key = product_key(values["name"]) if "name" in values else product.name_key
    _check_unique(
        db, shop_id, name_key, values.get("sku", product.sku), exclude_id=product.id,
        name_changed=name_key != product.name_key,
    )

    for name, value in values.items():
        setattr(product, name, value)
    product.name_key = name_key
    old, new = audit.changes(before, _snapshot(product))
    if new:
        product.updated_at = now
        audit.record(
            db, shop_id=shop_id, action="product.updated", entity_type="product", entity_id=product.id,
            now=now, before=old, after=new,
        )
    commit_or_conflict(db)
    return product


def _match_keys(key: str) -> set[str]:
    """The keys resolve() treats as the same name: "egg" and "eggs" (English only)."""
    keys = {key}
    if key.isascii():
        keys.add(key[:-1] if key.endswith("s") and len(key) > 3 else f"{key}s")
    return keys


@dataclass(frozen=True)
class AliasConflict:
    code: Literal["ALIAS_RESERVED_WORD", "ALIAS_IS_PRODUCT_NAME", "ALIAS_TAKEN"]
    other: Product | None = None  # the product that already has this name


def alias_conflict(db: Session, shop_id: int, product_id: int, alias: str) -> AliasConflict | None:
    """Why `alias` may not be saved for this product (user decision, 2026-12-11: one name finds one
    product, and the chat's own words are never product names), or None. Another product's name or
    confirmed alias counts whether that product is active or not (it can be reactivated)."""
    from app.modules.assistant.nlu.requests import is_command_alias  # pure; imported late (no cycle)

    if is_command_alias(alias):
        return AliasConflict("ALIAS_RESERVED_WORD")
    keys = _match_keys(product_key(alias))
    named = db.scalar(
        select(Product)
        .where(Product.shop_id == shop_id, Product.name_key.in_(keys), Product.id != product_id)
        .order_by(Product.id)
    )
    if named is not None:
        return AliasConflict("ALIAS_IS_PRODUCT_NAME", named)
    taken = db.scalar(
        select(Product)
        .where(
            Product.shop_id == shop_id,
            Product.id != product_id,
            Product.id.in_(select(ProductAlias.product_id).where(
                ProductAlias.shop_id == shop_id, ProductAlias.normalized.in_(keys)
            )),
        )
        .order_by(Product.id)
    )
    if taken is not None:
        return AliasConflict("ALIAS_TAKEN", taken)
    return None


def add_alias(
    db: Session, shop_id: int, product_id: int, text: str, now: datetime, *, commit: bool = True
) -> ProductAlias:
    """Save a confirmed alias. commit=False (Day 2, Shop-specific Memory) flushes inside the
    caller's transaction: the chat turn that received the explicit yes commits it once.
    A conflicting alias (another product's name or alias, or a chat command word) is refused."""
    product = get_product(db, shop_id, product_id)
    alias = validate_product_name(text, "alias")
    key = product_key(alias)
    if key == product.name_key or any(a.normalized == key for a in product.aliases):
        raise ConflictError(
            "ALIAS_ALREADY_KNOWN",
            f"{alias} is already a name of {product.name}.",
            details={"product_id": product.id},
        )
    conflict = alias_conflict(db, shop_id, product.id, alias)
    if conflict is not None and conflict.other is None:
        raise DomainError(
            "ALIAS_RESERVED_WORD",
            f"{alias} is a word the assistant uses for answers, payments or amounts, so it cannot be a product name.",
            details={"product_id": product.id},
        )
    if conflict is not None:
        assert conflict.other is not None
        what = "the name" if conflict.code == "ALIAS_IS_PRODUCT_NAME" else "already a name"
        raise ConflictError(
            conflict.code,
            f"{alias} is {what} of another product ({conflict.other.name}); one name must find one product.",
            details={"product_id": product.id, "other_product_id": conflict.other.id},
        )
    script = detect_script(alias)
    row = ProductAlias(
        shop_id=shop_id,
        product_id=product.id,
        alias=alias,
        normalized=key,
        script=script,
        language=LANGUAGE_FOR_SCRIPT.get(script),
        created_at=now,
    )
    db.add(row)
    db.flush()
    audit.record(
        db, shop_id=shop_id, action="product.alias_added", entity_type="product", entity_id=product.id,
        now=now, after={"alias_id": row.id, "alias": alias},
    )
    if not commit:
        return row
    commit_or_conflict(db)
    db.refresh(product)
    return row


def delete_alias(
    db: Session, shop_id: int, product_id: int, alias_id: int, now: datetime, *, commit: bool = True
) -> None:
    product = get_product(db, shop_id, product_id)
    row = next((a for a in product.aliases if a.id == alias_id), None)
    if row is None:
        raise NotFoundError("ALIAS_NOT_FOUND", f"Alias {alias_id} was not found.")
    audit.record(
        db, shop_id=shop_id, action="product.alias_removed", entity_type="product", entity_id=product.id,
        now=now, before={"alias_id": row.id, "alias": row.alias},
    )
    db.delete(row)
    if commit:
        commit_or_conflict(db)
    else:
        db.flush()


# --- Stock status ------------------------------------------------------------------------


def stock_status(product: Product, stock: int) -> str:
    if not product.track_stock:
        return "untracked"
    if stock <= 0:
        return "out"
    if product.low_stock_threshold_milli is not None and stock <= product.low_stock_threshold_milli:
        return "low"
    return "ok"


def list_products(
    db: Session, shop_id: int, *, search: str | None = None, include_inactive: bool = False
) -> list[tuple[Product, int]]:
    stmt = select(Product).where(Product.shop_id == shop_id)
    if not include_inactive:
        stmt = stmt.where(Product.is_active.is_(True))
    key = product_key(search) if search else ""
    if key:
        alias_ids = select(ProductAlias.product_id).where(
            ProductAlias.shop_id == shop_id, ProductAlias.normalized.contains(key)
        )
        stmt = stmt.where(
            or_(Product.name_key.contains(key), Product.sku.contains(key.upper()), Product.id.in_(alias_ids))
        )
    products = list(db.scalars(stmt.order_by(Product.name_key, Product.id)))
    levels = stock_levels(db, shop_id, [p.id for p in products])
    return [(p, levels.get(p.id, 0)) for p in products]


def low_stock(db: Session, shop_id: int) -> list[tuple[Product, int]]:
    """Active stock-tracked products that are out of stock or at or below their threshold."""
    rows = [(p, s) for p, s in list_products(db, shop_id) if stock_status(p, s) in ("low", "out")]
    # Out of stock first, then the lowest stock relative to the threshold.
    return sorted(rows, key=lambda r: (stock_status(*r) != "out", r[1], r[0].name_key))


# --- Resolution (exact keys only; similarity is a suggestion) ----------------------------


@dataclass
class ProductMatch:
    status: Literal["found", "ambiguous", "not_found"]
    products: list[Product] = field(default_factory=list)
    query: str = ""  # the words that matched (or all the words, when nothing matched)
    suggestions: list[Product] = field(default_factory=list)


def _exact(db: Session, shop_id: int, key: str) -> list[Product]:
    alias_ids = select(ProductAlias.product_id).where(
        ProductAlias.shop_id == shop_id, ProductAlias.normalized == key
    )
    stmt = select(Product).where(
        Product.shop_id == shop_id,
        Product.is_active.is_(True),
        or_(Product.name_key == key, Product.id.in_(alias_ids)),
    )
    return list(db.scalars(stmt.order_by(Product.id)))


def _suggest(db: Session, shop_id: int, words: list[str]) -> list[Product]:
    keys = {product_key(w) for w in words if product_key(w)}
    sounds = {phonetic_key(w) for w in words} - {""}
    found: list[Product] = []
    for product in db.scalars(
        select(Product).where(Product.shop_id == shop_id, Product.is_active.is_(True)).order_by(Product.id)
    ):
        names = [product.name] + [a.alias for a in product.aliases]
        tokens = {t for n in names for t in product_key(n).split()}
        if keys & tokens or sounds & {phonetic_key(t) for t in tokens}:
            found.append(product)
        if len(found) == SUGGESTION_LIMIT:
            break
    return found


def resolve(db: Session, shop_id: int, words: list[str]) -> ProductMatch:
    """Find the product named by `words` (a phrase from a message). The longest run of words
    that exactly matches a product name or a confirmed alias wins; nothing is guessed."""
    for size in range(len(words), 0, -1):
        for start in range(0, len(words) - size + 1):
            phrase = " ".join(words[start : start + size])
            key = product_key(phrase)
            matches = _exact(db, shop_id, key)
            if not matches and key.isascii():
                # English singular and plural: "eggs" finds "Egg", "egg" finds "Eggs".
                other = key[:-1] if key.endswith("s") and len(key) > 3 else f"{key}s"
                matches = _exact(db, shop_id, other)
            if matches:
                return ProductMatch("found" if len(matches) == 1 else "ambiguous", matches, phrase)
    return ProductMatch("not_found", [], " ".join(words), _suggest(db, shop_id, words))
