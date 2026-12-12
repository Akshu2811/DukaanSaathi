"""Shop-specific Memory (Day 2): what the shopkeeper has taught DukaanSaathi, read-only.

Memories are the confirmed product aliases (`product_aliases`) and verified customer aliases
(`customer_aliases`) of ONE shop. No new table: this module only lists them. Learning and
forgetting happen in the chat (assistant/dialogue.py) through the existing, audited
products / customers alias functions, and only after an explicit yes.
"""

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.customers.models import Customer, CustomerAlias
from app.modules.products.models import Product, ProductAlias


def product_memories(db: Session, shop_id: int) -> list[dict[str, Any]]:
    rows = db.execute(
        select(ProductAlias, Product)
        .join(Product, Product.id == ProductAlias.product_id)
        .where(ProductAlias.shop_id == shop_id, Product.shop_id == shop_id)
        .order_by(Product.name_key, ProductAlias.normalized, ProductAlias.id)
    ).all()
    return [
        {
            "alias_id": alias.id,
            "alias": alias.alias,
            "language": alias.language,
            "product": {"id": product.id, "code": product.code, "name": product.name, "is_active": product.is_active},
        }
        for alias, product in rows
    ]


def customer_memories(db: Session, shop_id: int) -> list[dict[str, Any]]:
    rows = db.execute(
        select(CustomerAlias, Customer)
        .join(Customer, Customer.id == CustomerAlias.customer_id)
        .where(CustomerAlias.shop_id == shop_id, Customer.shop_id == shop_id)
        .order_by(Customer.first_name_key, Customer.last_name_key, Customer.id, CustomerAlias.name_part,
                  CustomerAlias.normalized, CustomerAlias.id)
    ).all()
    return [
        {
            "alias_id": alias.id,
            "alias": alias.alias,
            "name_part": alias.name_part,
            "language": alias.language,
            "customer": {
                "id": customer.id, "code": customer.code, "full_name": customer.full_name,
                "is_active": customer.is_active,
            },
        }
        for alias, customer in rows
    ]


def list_memory(db: Session, shop_id: int) -> dict[str, list[dict[str, Any]]]:
    return {"products": product_memories(db, shop_id), "customers": customer_memories(db, shop_id)}
