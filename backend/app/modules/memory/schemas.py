from typing import Literal

from pydantic import BaseModel


class MemoryProduct(BaseModel):
    id: int
    code: str
    name: str
    is_active: bool


class MemoryCustomer(BaseModel):
    id: int
    code: str
    full_name: str
    is_active: bool


class ProductMemoryOut(BaseModel):
    alias_id: int
    alias: str
    language: str | None
    product: MemoryProduct


class CustomerMemoryOut(BaseModel):
    alias_id: int
    alias: str
    name_part: Literal["first", "last"]
    language: str | None
    customer: MemoryCustomer


class MemoryOut(BaseModel):
    products: list[ProductMemoryOut]
    customers: list[CustomerMemoryOut]
