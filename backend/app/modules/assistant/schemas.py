from datetime import datetime
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StrictInt, model_validator

from app.modules.customers.schemas import CustomerBrief
from app.modules.ledger.schemas import TransactionOut


class SelectionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    offer_id: str = Field(min_length=1, max_length=64)
    type: Literal["candidate", "suggestion", "verify_namesake"]
    customer_id: StrictInt


class MessageIn(BaseModel):
    """Exactly one of `text` (typed message) or `selection` (a tapped card)."""

    model_config = ConfigDict(extra="forbid")

    text: str | None = Field(default=None, max_length=500)
    selection: SelectionIn | None = None
    # The app's manual language choice. None = detect from each message.
    language_override: Literal["te", "hi", "en"] | None = None

    @model_validator(mode="after")
    def _exactly_one(self) -> Self:
        has_text = self.text is not None and bool(self.text.strip())
        if has_text == (self.selection is not None):
            raise ValueError("send exactly one of text or selection")
        return self


class TurnOut(BaseModel):
    id: int
    role: str
    text: str
    source: str
    created_at: datetime


class EvidenceOut(BaseModel):
    paise: int
    source: Literal["explicit", "structural", "answer", "derived"]
    text: str


class PendingActionOut(BaseModel):
    id: int
    kind: str
    status: str
    preview: dict[str, Any]
    evidence: dict[str, EvidenceOut]
    expires_at: datetime


class OfferOut(BaseModel):
    offer_id: str
    type: Literal["candidate", "suggestion", "verify_namesake"]
    customers: list[CustomerBrief]


class ConversationOut(BaseModel):
    id: int
    language: str
    step: str
    state_version: int
    turns: list[TurnOut]
    pending_action: PendingActionOut | None
    offer: OfferOut | None


class AssistantReply(BaseModel):
    conversation: ConversationOut
    # The ledger row saved (or replayed) by this turn, if any.
    transaction: TransactionOut | None = None
    customer_balance_paise: int | None = None
    replayed: bool = False
