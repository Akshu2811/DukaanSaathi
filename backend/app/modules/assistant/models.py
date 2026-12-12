"""Conversation state, turns and pending actions.

A pending action holds the exact ledger request that was previewed to the shopkeeper.
Database rules (migration 0004) keep confirmation safe:
- status and transaction_id change together: an action is 'confirmed' if and only if it
  points at a ledger row;
- one action produces at most one ledger row (UNIQUE transaction_id, and the action's
  idempotency_key is also the ledger row's key, which the ledger keeps unique per shop);
- a conversation has at most one live ('pending') action (partial unique index).
"""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    false,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, UTCDateTime

ACTION_STATUSES = ("pending", "confirmed", "cancelled", "expired", "superseded", "failed")


class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id"))
    language: Mapped[str] = mapped_column(String(8), default="en")
    language_locked: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # Dialogue state. Only written through a conditional UPDATE on state_version.
    state: Mapped[dict[str, Any]] = mapped_column(JSON)
    state_version: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime())
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime())


class ConversationTurn(Base):
    __tablename__ = "conversation_turns"
    __table_args__ = (
        CheckConstraint("role IN ('user', 'assistant')", name="role"),
        Index("ix_conversation_turns_conversation", "conversation_id", "id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id"))
    role: Mapped[str] = mapped_column(String(16))
    text: Mapped[str] = mapped_column(String(2000))
    language: Mapped[str | None] = mapped_column(String(8))
    # text | selection | button
    source: Mapped[str] = mapped_column(String(16))
    nlu: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime())


class PendingAction(Base):
    __tablename__ = "pending_actions"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'confirmed', 'cancelled', 'expired', 'superseded', 'failed')",
            name="status",
        ),
        CheckConstraint("kind IN ('sale', 'repayment')", name="kind"),
        CheckConstraint(
            "(status = 'confirmed' AND transaction_id IS NOT NULL) "
            "OR (status <> 'confirmed' AND transaction_id IS NULL)",
            name="confirmed_has_transaction",
        ),
        UniqueConstraint("shop_id", "idempotency_key"),
        UniqueConstraint("transaction_id"),
        Index(
            "uq_pending_actions_one_live",
            "conversation_id",
            unique=True,
            sqlite_where=text("status = 'pending'"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id"))
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id"))
    kind: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16))
    # The exact keyword arguments for ledger.record_* (without key/now/commit).
    payload: Mapped[dict[str, Any]] = mapped_column(JSON)
    # What the shopkeeper saw: amounts, customer, balance before/after.
    preview: Mapped[dict[str, Any]] = mapped_column(JSON)
    # Where each amount came from: {"total": {"paise", "source", "text"}, ...}
    evidence: Mapped[dict[str, Any]] = mapped_column(JSON)
    idempotency_key: Mapped[str] = mapped_column(String(64))
    transaction_id: Mapped[int | None] = mapped_column(ForeignKey("transactions.id"))
    error_code: Mapped[str | None] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime())
    created_at: Mapped[datetime] = mapped_column(UTCDateTime())
    resolved_at: Mapped[datetime | None] = mapped_column(UTCDateTime())


class PendingPurchase(Base):
    """Round 3 Module 2: a purchase proposed in the chat, waiting for the shopkeeper's yes.

    A separate table from the Round 2 `pending_actions` (which is left unchanged): its confirmed
    rows point to `purchases`, not to ledger transactions. The same rules apply: one live
    (pending) row per conversation, and confirmed <=> purchase_id IS NOT NULL. Migration 0008's
    trigger also refuses a pending purchase while the conversation has a pending sale or
    repayment, so a conversation never has two open previews.
    """

    __tablename__ = "pending_purchases"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'confirmed', 'cancelled', 'expired', 'superseded', 'failed')",
            name="status",
        ),
        CheckConstraint(
            "(status = 'confirmed' AND purchase_id IS NOT NULL) "
            "OR (status <> 'confirmed' AND purchase_id IS NULL)",
            name="confirmed_has_purchase",
        ),
        UniqueConstraint("shop_id", "idempotency_key"),
        UniqueConstraint("purchase_id"),
        Index(
            "uq_pending_purchases_one_live",
            "conversation_id",
            unique=True,
            sqlite_where=text("status = 'pending'"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id"))
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id"))
    status: Mapped[str] = mapped_column(String(16))
    # The keyword arguments for purchases.service.record_purchase (without key/now/commit).
    payload: Mapped[dict[str, Any]] = mapped_column(JSON)
    # What the shopkeeper saw: lines with stock after, total, paid, status, outstanding.
    preview: Mapped[dict[str, Any]] = mapped_column(JSON)
    idempotency_key: Mapped[str] = mapped_column(String(64))
    purchase_id: Mapped[int | None] = mapped_column(ForeignKey("purchases.id"))
    error_code: Mapped[str | None] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime())
    created_at: Mapped[datetime] = mapped_column(UTCDateTime())
    resolved_at: Mapped[datetime | None] = mapped_column(UTCDateTime())


class PendingExpense(Base):
    """Round 3 Module 3: an expense proposed in the chat, waiting for the shopkeeper's yes.

    The same rules as `pending_purchases`: one live (pending) row per conversation, and
    confirmed <=> expense_id IS NOT NULL. Migration 0010's trigger refuses a pending expense
    while the conversation has a pending sale, repayment or purchase (and a pending purchase
    while it has a pending expense), so a conversation never has two open previews.
    """

    __tablename__ = "pending_expenses"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'confirmed', 'cancelled', 'expired', 'superseded', 'failed')",
            name="status",
        ),
        CheckConstraint(
            "(status = 'confirmed' AND expense_id IS NOT NULL) "
            "OR (status <> 'confirmed' AND expense_id IS NULL)",
            name="confirmed_has_expense",
        ),
        UniqueConstraint("shop_id", "idempotency_key"),
        UniqueConstraint("expense_id"),
        Index(
            "uq_pending_expenses_one_live",
            "conversation_id",
            unique=True,
            sqlite_where=text("status = 'pending'"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id"))
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id"))
    status: Mapped[str] = mapped_column(String(16))
    # The keyword arguments for expenses.service.record_expense (without key/now/commit).
    payload: Mapped[dict[str, Any]] = mapped_column(JSON)
    # What the shopkeeper saw: category, amount, method, date.
    preview: Mapped[dict[str, Any]] = mapped_column(JSON)
    idempotency_key: Mapped[str] = mapped_column(String(64))
    expense_id: Mapped[int | None] = mapped_column(ForeignKey("expenses.id"))
    error_code: Mapped[str | None] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime())
    created_at: Mapped[datetime] = mapped_column(UTCDateTime())
    resolved_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
