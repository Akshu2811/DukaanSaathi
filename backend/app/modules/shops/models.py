from datetime import datetime

from sqlalchemy import Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.clock import utc_now
from app.core.db import Base, UTCDateTime

# Created by migration 0002 ("My Shop"). Before Round 3 Module 4, requests without an X-Shop-Id
# header used this shop; now the signed-in session decides. Give it an owner with
# `scripts/manage_users.py create-owner --shop-id 1 --username ...`.
DEFAULT_SHOP_ID = 1


class Shop(Base):
    __tablename__ = "shops"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)
