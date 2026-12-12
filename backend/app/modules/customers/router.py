from typing import Annotated

from fastapi import APIRouter, Query, Response

from app.core.clock import Now
from app.core.db import DbSession
from app.core.limits import DbId
from app.modules.customers import service
from app.modules.customers.schemas import (
    AliasCreate,
    AliasOut,
    CustomerCreate,
    CustomerOut,
    CustomerUpdate,
    CustomerWithBalance,
    IdentifyRequest,
    IdentifyResponse,
    RegisterCustomerResponse,
    TransliterateRequest,
    TransliterateResponse,
)
from app.modules.ledger.service import customer_balance
from app.modules.shops.deps import ShopId

router = APIRouter(tags=["customers"])


def _with_balance(customer: object, balance: int) -> CustomerWithBalance:
    return CustomerWithBalance(
        **CustomerOut.model_validate(customer).model_dump(), balance_paise=balance
    )


@router.get("/customers", response_model=list[CustomerWithBalance])
def list_customers(
    db: DbSession,
    shop_id: ShopId,
    q: Annotated[str | None, Query(max_length=100)] = None,
    include_inactive: bool = False,
) -> list[CustomerWithBalance]:
    rows = service.list_customers_with_balances(
        db, shop_id, search=q, include_inactive=include_inactive
    )
    return [_with_balance(customer, balance) for customer, balance in rows]


@router.post("/customers", response_model=RegisterCustomerResponse, status_code=201)
def register_customer(
    body: CustomerCreate, db: DbSession, shop_id: ShopId, now: Now
) -> RegisterCustomerResponse:
    customer, warnings = service.register_customer(db, shop_id, body, now)
    return RegisterCustomerResponse(
        customer=CustomerOut.model_validate(customer), warnings=warnings
    )


@router.post("/customers/transliterate", response_model=TransliterateResponse)
def transliterate(body: TransliterateRequest, _shop_id: ShopId) -> TransliterateResponse:
    """Latin-script spelling proposals for names given in Telugu or Hindi. Saves nothing."""
    return service.transliteration_proposals(body.first_name, body.last_name)


@router.post("/customers/identify", response_model=IdentifyResponse)
def identify_customer(body: IdentifyRequest, db: DbSession, shop_id: ShopId) -> IdentifyResponse:
    result = service.identify_customer(db, shop_id, body)
    return IdentifyResponse(
        status=result.status,
        customer=CustomerOut.model_validate(result.customer) if result.customer else None,
        matched_via=result.matched_via,
        candidates=[CustomerOut.model_validate(c) for c in result.candidates],
        requires_explicit_selection=result.requires_explicit_selection,
        not_found_at=result.not_found_at,
        suggestions=[CustomerOut.model_validate(c) for c in result.suggestions],
    )


@router.get("/customers/{customer_id}", response_model=CustomerWithBalance)
def get_customer(customer_id: DbId, db: DbSession, shop_id: ShopId) -> CustomerWithBalance:
    customer = service.get_customer(db, shop_id, customer_id)
    return _with_balance(customer, customer_balance(db, shop_id, customer.id))


@router.patch("/customers/{customer_id}", response_model=CustomerWithBalance)
def update_customer(
    customer_id: DbId, body: CustomerUpdate, db: DbSession, shop_id: ShopId, now: Now
) -> CustomerWithBalance:
    customer = service.update_customer(db, shop_id, customer_id, body, now)
    return _with_balance(customer, customer_balance(db, shop_id, customer.id))


@router.post("/customers/{customer_id}/aliases", response_model=AliasOut, status_code=201)
def add_alias(
    customer_id: DbId, body: AliasCreate, db: DbSession, shop_id: ShopId, now: Now
) -> AliasOut:
    alias = service.add_alias(db, shop_id, customer_id, body.name_part, body.alias, now)
    return AliasOut.model_validate(alias)


@router.delete("/customers/{customer_id}/aliases/{alias_id}", status_code=204)
def delete_alias(customer_id: DbId, alias_id: DbId, db: DbSession, shop_id: ShopId, now: Now) -> Response:
    service.delete_alias(db, shop_id, customer_id, alias_id, now)
    return Response(status_code=204)
