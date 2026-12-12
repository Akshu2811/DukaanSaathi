"""The confirmation part of every write request: an explicit yes and a client-generated key.

Every financial or stock write is two steps: `POST …/preview` (saves nothing), then `POST …`
with `"confirmed": true` and an `idempotency_key`. Retrying with the same key returns the
original record instead of saving twice (see app/core/idempotency.py).
"""

from typing import Self

from pydantic import BaseModel, Field, StrictBool, model_validator

IdempotencyKey = str


class Confirmation(BaseModel):
    confirmed: StrictBool
    idempotency_key: IdempotencyKey = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")

    @model_validator(mode="after")
    def _must_be_confirmed(self) -> Self:
        if self.confirmed is not True:
            raise ValueError("confirmed must be true; use the preview endpoint to check first")
        return self
