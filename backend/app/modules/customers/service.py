"""Customer registration, updates, aliases and progressive identification.

Identification (docs/architecture.md):
1. Exact normalized first name, matched against the canonical first name or a verified
   first-name alias.
2. More than one match: the surname is needed. It is matched against the canonical
   surname or a verified surname alias.
3. Still more than one: the registered mobile number is needed.
4. If the mobile number can't separate them, the candidates are listed for an explicit pick.
Any detail the caller provides must agree with the customer. Transliteration and phonetic
similarity only produce `suggestions`. The service never picks one of several candidates
and never merges customers.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, DomainError, NotFoundError
from app.modules.audit import service as audit
from app.modules.customers.models import Customer, CustomerAlias
from app.modules.customers.normalize import (
    normalize_mobile,
    normalize_name_key,
    validate_canonical_name,
    validate_name,
)
from app.modules.customers.schemas import (
    CustomerCreate,
    CustomerUpdate,
    IdentifyRequest,
    NameProposal,
    TransliterateResponse,
)
from app.modules.customers.transliterate import (
    LANGUAGE_FOR_SCRIPT,
    detect_script,
    is_latin,
    phonetic_key,
    propose_latin,
)
from app.modules.ledger.models import LedgerTransaction

SUGGESTION_LIMIT = 5


def _clean_optional(value: str | None) -> str | None:
    return value if value is not None and value.strip() else None


def get_customer(db: Session, shop_id: int, customer_id: int) -> Customer:
    customer = db.scalar(
        select(Customer).where(Customer.shop_id == shop_id, Customer.id == customer_id)
    )
    if customer is None:
        raise NotFoundError(
            "CUSTOMER_NOT_FOUND",
            f"Customer {customer_id} was not found.",
            details={"customer_id": customer_id},
        )
    return customer


def same_full_name_customers(
    db: Session, shop_id: int, first_key: str, last_key: str, *, exclude_id: int | None = None
) -> list[Customer]:
    stmt = select(Customer).where(
        Customer.shop_id == shop_id,
        Customer.first_name_key == first_key,
        Customer.last_name_key == last_key,
    )
    if exclude_id is not None:
        stmt = stmt.where(Customer.id != exclude_id)
    return list(db.scalars(stmt.order_by(Customer.id)))


def full_name_duplicate_ids(db: Session, shop_id: int, customer: Customer) -> list[int]:
    """Other ACTIVE customers with exactly the same canonical full name."""
    return [
        c.id
        for c in same_full_name_customers(
            db, shop_id, customer.first_name_key, customer.last_name_key, exclude_id=customer.id
        )
        if c.is_active
    ]


def _mobile_owner(db: Session, shop_id: int, mobile: str) -> Customer | None:
    return db.scalar(select(Customer).where(Customer.shop_id == shop_id, Customer.mobile == mobile))


def _new_alias(
    customer: Customer, shop_id: int, part: str, text: str, now: datetime
) -> CustomerAlias | None:
    """Build a verified alias, or None if it would duplicate the canonical name or an alias."""
    alias = validate_name(text, f"{part}_name alias")
    key = normalize_name_key(alias)
    canonical_key = customer.first_name_key if part == "first" else customer.last_name_key
    if key == canonical_key or any(a.name_part == part and a.normalized == key for a in customer.aliases):
        return None
    script = detect_script(alias)
    return CustomerAlias(
        shop_id=shop_id,
        name_part=part,
        alias=alias,
        normalized=key,
        script=script,
        language=LANGUAGE_FOR_SCRIPT.get(script),
        verified_at=now,
        created_at=now,
    )


def _aliases(aliases: list[CustomerAlias]) -> list[dict[str, str]]:
    return [{"name_part": a.name_part, "alias": a.alias} for a in aliases]


def _audit(db: Session, customer: Customer, action: str, now: datetime, *, before: dict | None = None,
           after: dict | None = None) -> None:
    """An audit event for a customer change, in the caller's transaction (Round 3 Module 4)."""
    audit.record(db, shop_id=customer.shop_id, action=action, entity_type="customer", entity_id=customer.id,
                 now=now, before=before, after=after)


def _flush(db: Session) -> None:
    """Flush for new ids, mapping a mobile conflict exactly as `_commit` does."""
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(
            "MOBILE_ALREADY_REGISTERED",
            "This mobile number is already registered to another customer.",
        ) from exc


def _commit(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(
            "MOBILE_ALREADY_REGISTERED",
            "This mobile number is already registered to another customer.",
        ) from exc


# --- Transliteration proposals -----------------------------------------------------------


def _proposal(text: str) -> NameProposal:
    script = detect_script(text) if text.strip() else "latin"
    latin = is_latin(text) or not text.strip()
    return NameProposal(
        input=text,
        script=script,
        language=LANGUAGE_FOR_SCRIPT.get(script),
        proposal=" ".join(text.split()) if latin else propose_latin(text),
        needs_confirmation=not latin,
    )


def transliteration_proposals(first_name: str, last_name: str) -> TransliterateResponse:
    first, last = _proposal(first_name), _proposal(last_name)
    return TransliterateResponse(
        first_name=first,
        last_name=last,
        needs_confirmation=first.needs_confirmation or last.needs_confirmation,
    )


# --- Registration and updates ------------------------------------------------------------


def register_customer(
    db: Session, shop_id: int, data: CustomerCreate, now: datetime, *, commit: bool = True
) -> tuple[Customer, list[str]]:
    """Register a customer. commit=False flushes inside the caller's transaction (the chat's
    confirmation turn), which commits once with its other changes."""
    first_name = validate_canonical_name(data.first_name, "first_name")
    last_name = validate_canonical_name(data.last_name, "last_name")
    first_key, last_key = normalize_name_key(first_name), normalize_name_key(last_name)
    raw_mobile = _clean_optional(data.mobile)
    mobile = normalize_mobile(raw_mobile) if raw_mobile else None

    natives = [
        (part, text)
        for part, text in (("first", data.native_first_name), ("last", data.native_last_name))
        if _clean_optional(text)
    ]
    if natives and not data.transliteration_confirmed:
        raise DomainError(
            "TRANSLITERATION_NOT_CONFIRMED",
            "Confirm the English spelling before registering this customer.",
        )

    same_name = same_full_name_customers(db, shop_id, first_key, last_key)
    if same_name and mobile is None:
        raise DomainError(
            "MOBILE_REQUIRED_FOR_DUPLICATE_NAME",
            f"A customer named {first_name} {last_name} already exists. "
            "A mobile number is required to tell them apart.",
            details={"existing_customer_ids": [c.id for c in same_name]},
        )
    if mobile is not None and (owner := _mobile_owner(db, shop_id, mobile)) is not None:
        raise ConflictError(
            "MOBILE_ALREADY_REGISTERED",
            "This mobile number is already registered to another customer.",
            details={"customer_id": owner.id},
        )

    customer = Customer(
        shop_id=shop_id,
        first_name=first_name,
        last_name=last_name,
        first_name_key=first_key,
        last_name_key=last_key,
        mobile=mobile,
        is_active=True,
        created_at=now,
    )
    customer.aliases = []
    for part, text in natives:
        alias = _new_alias(customer, shop_id, part, text or "", now)
        if alias is not None:
            customer.aliases.append(alias)
    db.add(customer)
    if commit:
        _flush(db)
    else:
        db.flush()
    _audit(db, customer, "customer.created", now, after={
        "first_name": customer.first_name, "last_name": customer.last_name, "mobile": customer.mobile,
        "aliases": _aliases(customer.aliases),
    })
    if commit:
        _commit(db)

    warnings = (
        ["SAME_NAME_CUSTOMER_WITHOUT_MOBILE"] if any(c.mobile is None for c in same_name) else []
    )
    return customer, warnings


def update_customer(
    db: Session, shop_id: int, customer_id: int, data: CustomerUpdate, now: datetime
) -> Customer:
    customer = get_customer(db, shop_id, customer_id)
    provided = data.model_fields_set

    first_name, last_name = customer.first_name, customer.last_name
    if "first_name" in provided:
        first_name = validate_canonical_name(data.first_name or "", "first_name")
    if "last_name" in provided:
        last_name = validate_canonical_name(data.last_name or "", "last_name")
    mobile = customer.mobile
    if "mobile" in provided:
        raw = _clean_optional(data.mobile)
        mobile = normalize_mobile(raw) if raw else None

    first_key, last_key = normalize_name_key(first_name), normalize_name_key(last_name)
    others = same_full_name_customers(db, shop_id, first_key, last_key, exclude_id=customer.id)
    if others and mobile is None:
        raise DomainError(
            "MOBILE_REQUIRED_FOR_DUPLICATE_NAME",
            f"Another customer is named {first_name} {last_name}. "
            "This customer needs a mobile number to tell them apart.",
            details={"existing_customer_ids": [c.id for c in others]},
        )
    if mobile is not None and mobile != customer.mobile:
        owner = _mobile_owner(db, shop_id, mobile)
        if owner is not None and owner.id != customer.id:
            raise ConflictError(
                "MOBILE_ALREADY_REGISTERED",
                "This mobile number is already registered to another customer.",
                details={"customer_id": owner.id},
            )

    previous_names = (("first", customer.first_name), ("last", customer.last_name))
    before_fields = {"first_name": customer.first_name, "last_name": customer.last_name, "mobile": customer.mobile}
    alias_count = len(customer.aliases)
    customer.first_name, customer.last_name = first_name, last_name
    customer.first_name_key, customer.last_name_key = first_key, last_key
    customer.mobile = mobile

    if data.keep_previous_name_as_alias:
        # Compared against the NEW canonical names: an unchanged part creates no alias.
        for part, old in previous_names:
            previous = _new_alias(customer, shop_id, part, old, now)
            if previous is not None:
                customer.aliases.append(previous)
    # An alias equal to the new canonical name is now redundant, but it stays: it was verified,
    # and removing it is the shopkeeper's choice (DELETE .../aliases/{id}).
    old, new = audit.changes(before_fields, {"first_name": first_name, "last_name": last_name, "mobile": mobile})
    added = customer.aliases[alias_count:]
    if added:
        new = new | {"aliases_added": _aliases(added)}
    if old or new:
        _flush(db)
        _audit(db, customer, "customer.updated", now, before=old, after=new)
    _commit(db)
    return customer


def add_alias(
    db: Session,
    shop_id: int,
    customer_id: int,
    name_part: str,
    text: str,
    now: datetime,
    *,
    commit: bool = True,
) -> CustomerAlias:
    customer = get_customer(db, shop_id, customer_id)
    alias = validate_name(text, "alias")
    key = normalize_name_key(alias)
    canonical_key = customer.first_name_key if name_part == "first" else customer.last_name_key
    if key == canonical_key:
        raise DomainError(
            "ALIAS_MATCHES_CANONICAL", "This spelling is already the customer's saved name."
        )
    if any(a.name_part == name_part and a.normalized == key for a in customer.aliases):
        raise ConflictError("ALIAS_ALREADY_EXISTS", "This spelling is already saved.")
    created = _new_alias(customer, shop_id, name_part, alias, now)
    assert created is not None
    customer.aliases.append(created)
    db.flush()
    _audit(db, customer, "customer.alias_added", now,
           after={"alias_id": created.id, "name_part": name_part, "alias": created.alias})
    if commit:
        db.commit()
    return created


def delete_alias(
    db: Session, shop_id: int, customer_id: int, alias_id: int, now: datetime, *, commit: bool = True
) -> None:
    customer = get_customer(db, shop_id, customer_id)
    alias = next((a for a in customer.aliases if a.id == alias_id), None)
    if alias is None:
        raise NotFoundError("ALIAS_NOT_FOUND", f"Alias {alias_id} was not found.")
    # The alias row is deleted (Round 2 behaviour, unchanged); the audit log keeps what it was.
    _audit(db, customer, "customer.alias_removed", now,
           before={"alias_id": alias.id, "name_part": alias.name_part, "alias": alias.alias})
    customer.aliases.remove(alias)
    db.delete(alias)
    if commit:
        db.commit()
    else:
        db.flush()  # the chat's forget turn (Day 2) commits once with its other changes


# --- Listing -----------------------------------------------------------------------------


def _balances_subquery(shop_id: int):  # type: ignore[no-untyped-def]
    return (
        select(
            LedgerTransaction.customer_id.label("customer_id"),
            func.sum(LedgerTransaction.balance_delta_paise).label("balance"),
        )
        .where(
            LedgerTransaction.shop_id == shop_id,
            LedgerTransaction.customer_id.is_not(None),
        )
        .group_by(LedgerTransaction.customer_id)
        .subquery()
    )


def list_customers_with_balances(
    db: Session, shop_id: int, *, search: str | None = None, include_inactive: bool = False
) -> list[tuple[Customer, int]]:
    """For browsing only: search is a prefix filter, never used to assign transactions."""
    balances = _balances_subquery(shop_id)
    stmt = (
        select(Customer, func.coalesce(balances.c.balance, 0))
        .outerjoin(balances, balances.c.customer_id == Customer.id)
        .where(Customer.shop_id == shop_id)
        .order_by(Customer.first_name_key, Customer.last_name_key, Customer.id)
    )
    if not include_inactive:
        stmt = stmt.where(Customer.is_active.is_(True))
    key = normalize_name_key(search) if search else ""
    if key:
        alias_match = select(CustomerAlias.customer_id).where(
            CustomerAlias.shop_id == shop_id,
            CustomerAlias.normalized.startswith(key, autoescape=True),
        )
        stmt = stmt.where(
            Customer.first_name_key.startswith(key, autoescape=True)
            | Customer.last_name_key.startswith(key, autoescape=True)
            | (Customer.first_name_key + " " + Customer.last_name_key).startswith(
                key, autoescape=True
            )
            | Customer.mobile.startswith(key, autoescape=True)
            | Customer.id.in_(alias_match)
        )
    return [(customer, int(balance)) for customer, balance in db.execute(stmt)]


def customers_with_outstanding(
    db: Session, shop_id: int, *, limit: int
) -> list[tuple[Customer, int]]:
    balances = _balances_subquery(shop_id)
    stmt = (
        select(Customer, balances.c.balance)
        .join(balances, balances.c.customer_id == Customer.id)
        .where(Customer.shop_id == shop_id, balances.c.balance > 0)
        .order_by(balances.c.balance.desc(), Customer.id)
        .limit(limit)
    )
    return [(customer, int(balance)) for customer, balance in db.execute(stmt)]


# --- Identification ----------------------------------------------------------------------

IdentifyStatus = Literal["matched", "needs_surname", "needs_mobile", "not_found"]


@dataclass
class IdentifyResult:
    status: IdentifyStatus
    customer: Customer | None = None
    matched_via: Literal["canonical", "alias"] | None = None
    candidates: list[Customer] = field(default_factory=list)
    requires_explicit_selection: bool = False
    not_found_at: Literal["first_name", "last_name", "mobile"] | None = None
    suggestions: list[Customer] = field(default_factory=list)


def _part_matches(customer: Customer, part: str, key: str) -> Literal["canonical", "alias"] | None:
    canonical = customer.first_name_key if part == "first" else customer.last_name_key
    if canonical == key:
        return "canonical"
    if any(a.name_part == part and a.normalized == key for a in customer.aliases):
        return "alias"
    return None


def _sounds_like(customer: Customer, part: str, spoken_key: str) -> bool:
    canonical = customer.first_name if part == "first" else customer.last_name
    spellings = [canonical] + [a.alias for a in customer.aliases if a.name_part == part]
    return any(phonetic_key(s) == spoken_key for s in spellings)


def _active_customers(db: Session, shop_id: int) -> list[Customer]:
    return list(
        db.scalars(
            select(Customer)
            .where(Customer.shop_id == shop_id, Customer.is_active.is_(True))
            .order_by(Customer.first_name_key, Customer.last_name_key, Customer.id)
        )
    )


def customer_with_mobile(db: Session, shop_id: int, mobile: str) -> Customer | None:
    """The customer (active or not) registered with this normalized mobile number in the shop."""
    return _mobile_owner(db, shop_id, mobile)


def customers_named(
    db: Session, shop_id: int, part: str, key: str, *, exclude_id: int | None = None
) -> list[Customer]:
    """Active customers whose canonical name part or a verified alias equals this exact key."""
    return [
        c
        for c in _active_customers(db, shop_id)
        if c.id != exclude_id and _part_matches(c, part, key) is not None
    ]


def identify_customer(db: Session, shop_id: int, request: IdentifyRequest) -> IdentifyResult:
    first_key = normalize_name_key(request.first_name)
    if not first_key:
        raise DomainError(
            "NAME_REQUIRED", "first_name is required.", details={"field": "first_name"}
        )

    active = _active_customers(db, shop_id)
    via: dict[int, set[str]] = {}
    candidates: list[Customer] = []
    for customer in active:
        how = _part_matches(customer, "first", first_key)
        if how is not None:
            candidates.append(customer)
            via[customer.id] = {how}
    candidates.sort(key=lambda c: (c.last_name_key, c.id))

    if not candidates:
        spoken = phonetic_key(request.first_name)
        suggestions = [c for c in active if _sounds_like(c, "first", spoken)][:SUGGESTION_LIMIT]
        return IdentifyResult("not_found", not_found_at="first_name", suggestions=suggestions)

    last_name = _clean_optional(request.last_name)
    if last_name is not None:
        last_key = normalize_name_key(last_name)
        narrowed = []
        for c in candidates:
            how = _part_matches(c, "last", last_key)
            if how is not None:
                narrowed.append(c)
                via[c.id].add(how)
        if not narrowed:
            spoken = phonetic_key(last_name)
            suggestions = [c for c in candidates if _sounds_like(c, "last", spoken)]
            return IdentifyResult(
                "not_found", not_found_at="last_name", suggestions=suggestions[:SUGGESTION_LIMIT]
            )
        candidates = narrowed
    elif len(candidates) > 1:
        return IdentifyResult("needs_surname", candidates=candidates)

    raw_mobile = _clean_optional(request.mobile)
    if raw_mobile is not None:
        mobile = normalize_mobile(raw_mobile)
        candidates = [c for c in candidates if c.mobile == mobile]
        if not candidates:
            return IdentifyResult("not_found", not_found_at="mobile")
    elif len(candidates) > 1:
        return IdentifyResult(
            "needs_mobile",
            candidates=candidates,
            requires_explicit_selection=any(c.mobile is None for c in candidates),
        )

    # Exactly one remains: the mobile is unique per shop, and every other path returned above.
    assert len(candidates) == 1
    match = candidates[0]
    return IdentifyResult(
        "matched", customer=match, matched_via="alias" if "alias" in via[match.id] else "canonical"
    )
