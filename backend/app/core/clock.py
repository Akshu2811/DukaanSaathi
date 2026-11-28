"""The current time, injectable so tests can control business-day boundaries."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, Request


def utc_now() -> datetime:
    return datetime.now(UTC)


def get_now(request: Request) -> datetime:
    return request.app.state.clock()


Now = Annotated[datetime, Depends(get_now)]
