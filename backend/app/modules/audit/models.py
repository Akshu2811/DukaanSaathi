"""The audit log: one append-only row per important change (Round 3, migration 0006).

Rows are written in the same database transaction as the change they describe, so a change
and its audit row are saved together or not at all. Triggers reject UPDATE and DELETE.

`actor_user_id` stays empty until shop-owner authentication exists (Round 3 Module 4). It has
no foreign key on purpose: an audit row must outlive the user record it names.
"""

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, UTCDateTime


class AuditEvent(Base):
    __tablename__ = "audit_events"
    __table_args__ = (
        Index("ix_audit_events_shop_entity", "shop_id", "entity_type", "entity_id"),
        Index("ix_audit_events_shop_id", "shop_id", "id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # Empty only for events with no shop (for example a failed login, from Module 4).
    shop_id: Mapped[int | None] = mapped_column(ForeignKey("shops.id"))
    actor_user_id: Mapped[int | None] = mapped_column(Integer)
    # For example "product.created", "stock.adjusted".
    action: Mapped[str] = mapped_column(String(64))
    entity_type: Mapped[str] = mapped_column(String(32))
    entity_id: Mapped[int | None] = mapped_column(Integer)
    # The changed fields before and after. Never secrets (passwords, tokens, API keys).
    before: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    after: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime())
