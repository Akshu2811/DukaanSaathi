"""Bounds for ids and dates that arrive in a request (path, query or body).

Without them a value the database or the calendar cannot hold fails deep inside the request and
answers 500: SQLite integers are 64-bit, and the first and last calendar days cannot be shifted to
UTC or to the next day. With them the request is refused with 422 VALIDATION_ERROR.

Ids have no lower limit of 1 on purpose: 0 and negative ids have always answered 404 ("not found").
Response models keep plain `int` and `date`.
"""

from datetime import date
from typing import Annotated

from pydantic import Field, StrictInt

MAX_DB_ID = 2**63 - 1  # SQLite's largest integer
MIN_DATE = date(2000, 1, 1)
MAX_DATE = date(2100, 12, 31)

_ID_RANGE = Field(ge=-MAX_DB_ID, le=MAX_DB_ID)

DbId = Annotated[int, _ID_RANGE]
StrictDbId = Annotated[StrictInt, _ID_RANGE]  # JSON bodies that also refuse "5" and true
CalendarDate = Annotated[date, Field(ge=MIN_DATE, le=MAX_DATE)]
