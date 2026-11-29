from datetime import datetime
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StrictInt, model_validator

from app.modules.customers.schemas import CustomerBrief
from app.modules.ledger.schemas import TransactionOut


CUSTOMER_SELECTIONS = ("candidate", "suggestion", "verify_namesake", "remember_alias")


class SelectionIn(BaseModel):
    """A tapped card. Customer cards carry the customer's id; the registration card's Yes and
    any card's No ("decline") do not."""

    model_config = ConfigDict(extra="forbid")

    offer_id: str = Field(min_length=1, max_length=64)
    type: Literal[
        "candidate", "suggestion", "verify_namesake", "remember_alias", "confirm_registration", "decline"
    ]
    customer_id: StrictInt | None = None

    @model_validator(mode="after")
    def _customer_when_needed(self) -> Self:
        if self.type in CUSTOMER_SELECTIONS and self.customer_id is None:
            raise ValueError(f"customer_id is required for a {self.type} selection")
        return self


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
    source: Literal["explicit", "structural", "answer", "derived", "model"]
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
    type: Literal["candidate", "suggestion", "verify_namesake", "remember_alias", "confirm_registration"]
    customers: list[CustomerBrief]


class AliasProposalOut(BaseModel):
    name_part: Literal["first", "last"]
    alias: str


class ProposalOut(BaseModel):
    """An alias or a new customer waiting for the shopkeeper's yes. Not saved yet."""

    kind: Literal["alias", "registration"]
    # alias
    customer: CustomerBrief | None = None
    aliases: list[AliasProposalOut] = []
    shared_with: list[CustomerBrief] = []  # other customers who answer to the same name
    # registration (canonical Latin names; native_* are the spellings as said)
    awaiting: str | None = None  # "name" / "surname" / "mobile" while details are missing
    first_name: str | None = None
    last_name: str | None = None
    mobile: str | None = None
    native_first_name: str | None = None
    native_last_name: str | None = None
    same_name: list[CustomerBrief] = []  # existing customers with this name


class ConversationOut(BaseModel):
    id: int
    language: str
    step: str
    state_version: int
    turns: list[TurnOut]
    pending_action: PendingActionOut | None
    offer: OfferOut | None
    proposal: ProposalOut | None = None


class AssistantReply(BaseModel):
    conversation: ConversationOut
    # The ledger row saved (or replayed) by this turn, if any.
    transaction: TransactionOut | None = None
    customer_balance_paise: int | None = None
    replayed: bool = False
    # A read-only answer: {"type": "balance" | "history" | "summary", ...}, amounts in paise.
    result: dict[str, Any] | None = None
