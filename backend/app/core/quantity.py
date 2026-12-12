"""Stock quantities are integers in thousandths of the product's unit ("milli-units").

2.5 kg = 2500, 1 packet = 1000, 250 g of a product sold in kg = 250. Like money (integer
paise), quantities never pass through floats: exact sums, no rounding drift. A product that
can only be sold in whole units (packets, pieces) accepts multiples of 1000 only.
"""

from typing import Annotated

from pydantic import Field, StrictInt

from app.core.errors import DomainError

MILLI = 1000
# Upper bound per movement and per stock level: one million units. Guards against typos.
MAX_QUANTITY_MILLI = 1_000_000 * MILLI

QuantityMilli = Annotated[StrictInt, Field(gt=0, le=MAX_QUANTITY_MILLI)]
NonNegativeQuantityMilli = Annotated[StrictInt, Field(ge=0, le=MAX_QUANTITY_MILLI)]
SignedQuantityMilli = Annotated[StrictInt, Field(ge=-MAX_QUANTITY_MILLI, le=MAX_QUANTITY_MILLI)]


def format_quantity(milli: int) -> str:
    """1000 → "1", 2500 → "2.5", 250 → "0.25", -1500 → "-1.5". Integer arithmetic only."""
    sign = "-" if milli < 0 else ""
    whole, frac = divmod(abs(milli), MILLI)
    if not frac:
        return f"{sign}{whole}"
    return f"{sign}{whole}.{frac:03d}".rstrip("0")


def require_quantity_in_range(milli: int, *, field: str) -> None:
    """The `QuantityMilli` rule (above zero, at most MAX_QUANTITY_MILLI) for quantities that did
    not come through a request schema: the chat reads them from a message."""
    if milli <= 0:
        raise DomainError(
            "QUANTITY_NOT_POSITIVE",
            "The quantity must be more than zero.",
            details={"field": field, "quantity_milli": milli},
        )
    if milli > MAX_QUANTITY_MILLI:
        raise DomainError(
            "QUANTITY_TOO_LARGE",
            "The quantity is too large.",
            details={"field": field, "quantity_milli": milli, "max_quantity_milli": MAX_QUANTITY_MILLI},
        )


def require_whole_units(milli: int, *, field: str) -> None:
    """Raise QUANTITY_NOT_WHOLE unless the quantity is a whole number of units."""
    if milli % MILLI:
        raise DomainError(
            "QUANTITY_NOT_WHOLE",
            "This product is counted in whole units only.",
            details={"field": field, "quantity_milli": milli},
        )
