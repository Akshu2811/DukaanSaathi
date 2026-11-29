from fastapi import APIRouter, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.clock import Now
from app.core.db import DbSession
from app.modules.assistant import service
from app.modules.assistant.dialogue import Selection
from app.modules.assistant.models import Conversation
from app.modules.assistant.schemas import (
    AliasProposalOut,
    AssistantReply,
    ConversationOut,
    EvidenceOut,
    MessageIn,
    OfferOut,
    PendingActionOut,
    ProposalOut,
    TurnOut,
)
from app.modules.customers.models import Customer
from app.modules.customers.schemas import CustomerBrief
from app.modules.ledger.router import transaction_out
from app.modules.shops.deps import ShopId

router = APIRouter(tags=["assistant"])


def _ttl(request: Request) -> int:
    return int(request.app.state.settings.assistant_pending_ttl_seconds)


def _tz(request: Request) -> str:
    return str(request.app.state.settings.business_timezone)


def _conversation_out(db: Session, shop_id: int, conversation: Conversation) -> ConversationOut:
    state = conversation.state or {}
    action = service.live_action(db, conversation)
    offer = state.get("offer")
    out = ConversationOut(
        id=conversation.id,
        language=conversation.language,
        step=state.get("step", "idle"),
        state_version=conversation.state_version,
        turns=[
            TurnOut(id=t.id, role=t.role, text=t.text, source=t.source, created_at=t.created_at)
            for t in service.turns_of(db, conversation.id)
        ],
        pending_action=(
            PendingActionOut(
                id=action.id,
                kind=action.kind,
                status=action.status,
                preview=action.preview,
                evidence={k: EvidenceOut(**v) for k, v in action.evidence.items()},
                expires_at=action.expires_at,
            )
            if action is not None
            else None
        ),
        offer=(
            OfferOut(
                offer_id=offer["offer_id"],
                type=offer["type"],
                customers=[
                    CustomerBrief.model_validate(c)
                    for c in service.offered_customers(db, shop_id, conversation)
                ],
            )
            if offer
            else None
        ),
        proposal=_proposal_out(db, shop_id, state.get("proposal")),
    )
    db.rollback()  # reads only; release the lock
    return out


def _briefs(db: Session, shop_id: int, ids: list[int]) -> list[CustomerBrief]:
    found = {c.id: c for c in db.scalars(select(Customer).where(Customer.shop_id == shop_id, Customer.id.in_(ids)))}
    return [CustomerBrief.model_validate(found[i]) for i in ids if i in found]


def _proposal_out(db: Session, shop_id: int, proposal: dict | None) -> ProposalOut | None:
    """What the alias / registration card shows. Nothing in it is saved until confirmed."""
    if not proposal:
        return None
    if proposal["kind"] == "alias":
        customers = _briefs(db, shop_id, [proposal["customer_id"]])
        return ProposalOut(
            kind="alias",
            customer=customers[0] if customers else None,
            aliases=[AliasProposalOut(**a) for a in proposal["aliases"]],
            shared_with=_briefs(db, shop_id, proposal.get("shared_with_ids", [])),
        )
    return ProposalOut(
        kind="registration",
        awaiting=proposal.get("awaiting"),
        first_name=proposal.get("canonical_first") or proposal.get("first"),
        last_name=proposal.get("canonical_last") or proposal.get("last"),
        mobile=proposal.get("mobile"),
        native_first_name=proposal.get("native_first"),
        native_last_name=proposal.get("native_last"),
        same_name=_briefs(db, shop_id, proposal.get("existing_ids", [])),
    )


def _reply(db: Session, shop_id: int, result: service.TurnResult) -> AssistantReply:
    transaction = transaction_out(result.transaction, {}) if result.transaction is not None else None
    return AssistantReply(
        conversation=_conversation_out(db, shop_id, result.conversation),
        transaction=transaction,
        customer_balance_paise=result.balance_paise,
        replayed=result.replayed,
        result=result.result,
    )


@router.post("/assistant/conversations", response_model=ConversationOut, status_code=201)
def create_conversation(db: DbSession, shop_id: ShopId, now: Now) -> ConversationOut:
    conversation = service.create_conversation(db, shop_id, now)
    return _conversation_out(db, shop_id, conversation)


@router.get("/assistant/conversations/{conversation_id}", response_model=ConversationOut)
def get_conversation(conversation_id: int, db: DbSession, shop_id: ShopId) -> ConversationOut:
    return _conversation_out(db, shop_id, service.get_conversation(db, shop_id, conversation_id))


@router.post("/assistant/conversations/{conversation_id}/messages", response_model=AssistantReply)
def send_message(
    conversation_id: int, body: MessageIn, request: Request, db: DbSession, shop_id: ShopId, now: Now
) -> AssistantReply:
    if body.selection is not None:
        selection = Selection(
            offer_id=body.selection.offer_id,
            type=body.selection.type,
            customer_id=body.selection.customer_id,
        )
        result = service.handle_selection(
            db, shop_id, conversation_id, selection, now, _ttl(request), body.language_override,
            timezone=_tz(request),
        )
    else:
        assert body.text is not None
        result = service.handle_text(
            db, shop_id, conversation_id, body.text, now, _ttl(request), body.language_override,
            timezone=_tz(request), llm=request.app.state.providers.llm,
        )
    return _reply(db, shop_id, result)


@router.post("/assistant/actions/{action_id}/confirm", response_model=AssistantReply)
def confirm_action(
    action_id: int, request: Request, db: DbSession, shop_id: ShopId, now: Now
) -> AssistantReply:
    return _reply(db, shop_id, service.handle_confirm(db, shop_id, action_id, now, _ttl(request)))


@router.post("/assistant/actions/{action_id}/cancel", response_model=AssistantReply)
def cancel_action(
    action_id: int, request: Request, db: DbSession, shop_id: ShopId, now: Now
) -> AssistantReply:
    return _reply(db, shop_id, service.handle_cancel(db, shop_id, action_id, now, _ttl(request)))
