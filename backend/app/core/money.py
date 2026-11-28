"""Money is always an integer number of paise. Floats are never accepted or produced."""

from typing import Annotated

from pydantic import Field, StrictInt

# Upper bound per transaction: ₹1 crore. It guards against typos such as extra zeros.
MAX_AMOUNT_PAISE = 1_000_000_000

# StrictInt rejects floats (200.0), numeric strings ("200") and booleans.
Paise = Annotated[StrictInt, Field(ge=0, le=MAX_AMOUNT_PAISE)]
PositivePaise = Annotated[StrictInt, Field(gt=0, le=MAX_AMOUNT_PAISE)]
