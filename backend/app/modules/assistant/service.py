"""Runs conversation turns with the approved transaction design.

1. The request's first query (the shop check) opened a write-locked transaction. It is
   ended BEFORE language understanding runs, so no database lock is held during
   extraction (and, from later milestones, during LLM or speech calls).
2. Extraction depends only on the message text, never on conversation state.
3. One locked transaction then reads the CURRENT conversation state, applies the turn,
   writes any pending-action or ledger changes, appends the turn rows, and stores the new
   state with a conditional UPDATE … WHERE state_version = :read_version.
   Zero rows updated means another writer got in between: everything rolls back
   (CONVERSATION_CHANGED). On SQLite the lock already serializes turns, so two concurrent
   messages are applied one after the other and neither overwrites the other.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, DomainError, NotFoundError
from app.modules.assistant import pending, pending_expenses, pending_purchases
from app.modules.assistant.dialogue import Selection, Turn, initial_state
from app.modules.assistant.models import Conversation, ConversationTurn, PendingAction, PendingExpense, PendingPurchase
from app.modules.assistant.nlu import language as lang
from app.modules.assistant.nlu.llm import improve
from app.modules.assistant.nlu.requests import understand
from app.modules.assistant.nlu.rules import Parsed
from app.modules.customers.models import Customer
from app.modules.ledger.models import LedgerTransaction
from app.modules.expenses.models import Expense
from app.modules.purchases.models import Purchase
from app.providers.base import LLMProvider

MAX_ATTEMPTS = 3
TURN_HISTORY = 100


def extract(text: str, llm: LLMProvider | None = None) -> Parsed:
    """Language understanding: the rules, then the LLM for messages they cannot fully read
    (milestone 2D; see nlu/llm.py). Must not touch the database, and runs with no database
    transaction open, so a slow LLM call never holds a lock."""
    return improve(understand(text), llm)


@dataclass
class TurnResult:
    conversation: Conversation
    transaction: LedgerTransaction | None
    balance_paise: int | None
    replayed: bool
    result: dict | None = None  # a read-only answer (balance, history, today's summary)
    # Round 3: a purchase saved (or replayed) by this turn; separate from `transaction`.
    purchase: Purchase | None = None
    purchase_replayed: bool = False
    # Round 3 Module 3: an expense saved (or replayed) by this turn.
    expense: Expense | None = None
    expense_replayed: bool = False


DEFAULT_TIMEZONE = "Asia/Kolkata"


def create_conversation(db: Session, shop_id: int, now: datetime) -> Conversation:
    conversation = Conversation(
        shop_id=shop_id,
        language="en",
        language_locked=False,
        state=initial_state(),
        state_version=0,
        created_at=now,
        updated_at=now,
    )
    db.add(conversation)
    db.commit()
    return conversation


def get_conversation(db: Session, shop_id: int, conversation_id: int) -> Conversation:
    conversation = db.scalar(
        select(Conversation).where(Conversation.id == conversation_id, Conversation.shop_id == shop_id)
    )
    if conversation is None:
        raise NotFoundError("CONVERSATION_NOT_FOUND", f"Conversation {conversation_id} was not found.")
    db.refresh(conversation)  # always the committed state, never a cached copy
    return conversation


def write_state(
    db: Session,
    conversation_id: int,
    *,
    expected_version: int,
    state: dict,
    now: datetime,
    language: str | None = None,
) -> None:
    """Conditional write: fails if anyone changed the conversation since it was read."""
    values: dict = {"state": state, "state_version": expected_version + 1, "updated_at": now}
    if language is not None:
        values["language"] = language
    result = db.execute(
        update(Conversation)
        .where(Conversation.id == conversation_id, Conversation.state_version == expected_version)
        .values(**values)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        raise ConflictError(
            "CONVERSATION_CHANGED",
            "The conversation changed at the same time. Please look at the latest messages and try again.",
        )


def _run_turn(
    db: Session,
    *,
    shop_id: int,
    conversation_id: int,
    now: datetime,
    ttl_seconds: int,
    user_text: str,
    source: str,
    apply: Callable[[Turn], None],
    detected: str | None = None,
    override: str | None = None,
    timezone: str = DEFAULT_TIMEZONE,
) -> TurnResult:
    failures: dict[int, DomainError] = {}
    purchase_failures: dict[int, DomainError] = {}
    expense_failures: dict[int, DomainError] = {}
    for _ in range(MAX_ATTEMPTS):
        try:
            conversation = get_conversation(db, shop_id, conversation_id)  # BEGIN IMMEDIATE
            version = conversation.state_version
            # Reply language: the manual choice, else a confident detection, else keep the current one.
            language = override or detected or conversation.language or "en"
            turn = Turn(
                db=db,
                shop_id=shop_id,
                conversation_id=conversation.id,
                now=now,
                ttl_seconds=ttl_seconds,
                state=conversation.state,
                next_version=version + 1,
                language=language,
                timezone=timezone,
                failures=failures,
                purchase_failures=purchase_failures,
                expense_failures=expense_failures,
            )
            apply(turn)
            db.add(
                ConversationTurn(
                    conversation_id=conversation.id, role="user", text=user_text[:2000],
                    language=language, source=source, created_at=now,
                )
            )
            for message in turn.messages:
                db.add(
                    ConversationTurn(
                        conversation_id=conversation.id, role="assistant", text=message,
                        language=language, source="text", created_at=now,
                    )
                )
            db.flush()
            write_state(
                db, conversation.id, expected_version=version, state=turn.state, now=now, language=language
            )
            db.commit()
        except pending.ConfirmValidationFailed as failed:
            db.rollback()
            failures[failed.action_id] = failed.error
            continue
        except pending_purchases.PurchaseConfirmFailed as failed:
            db.rollback()
            purchase_failures[failed.action_id] = failed.error
            continue
        except pending_expenses.ExpenseConfirmFailed as failed:
            db.rollback()
            expense_failures[failed.action_id] = failed.error
            continue
        except pending.RetryTurn:
            db.rollback()
            continue
        except Exception:
            db.rollback()
            raise
        if turn.after_commit_error is not None:
            raise turn.after_commit_error
        return TurnResult(
            conversation=get_conversation(db, shop_id, conversation_id),
            transaction=turn.transaction,
            balance_paise=turn.balance_paise,
            replayed=turn.replayed,
            result=turn.result,
            purchase=turn.purchase,
            purchase_replayed=turn.purchase_replayed,
            expense=turn.expense,
            expense_replayed=turn.expense_replayed,
        )
    raise ConflictError(
        "CONVERSATION_CHANGED", "The conversation is busy. Please try again in a moment."
    )


def handle_text(
    db: Session,
    shop_id: int,
    conversation_id: int,
    text: str,
    now: datetime,
    ttl_seconds: int,
    language_override: str | None = None,
    timezone: str = DEFAULT_TIMEZONE,
    llm: LLMProvider | None = None,
) -> TurnResult:
    db.rollback()  # end the shop-check transaction: no lock is held during extraction
    parsed = extract(text, llm)
    detected = lang.detect(text).language  # pure; the current language is read in the turn
    return _run_turn(
        db, shop_id=shop_id, conversation_id=conversation_id, now=now, ttl_seconds=ttl_seconds,
        user_text=text.strip(), source="text", apply=lambda t: t.on_text(parsed),
        detected=detected, override=language_override, timezone=timezone,
    )


def handle_selection(
    db: Session,
    shop_id: int,
    conversation_id: int,
    selection: Selection,
    now: datetime,
    ttl_seconds: int,
    language_override: str | None = None,
    timezone: str = DEFAULT_TIMEZONE,
) -> TurnResult:
    db.rollback()
    if selection.type == "remember_alias":
        user_text = "[Remember this spelling]"
    elif selection.type == "confirm_registration":
        user_text = "[Register customer]"
    elif selection.type == "decline":
        user_text = "[No]"
    else:
        label = "Verified" if selection.type == "verify_namesake" else "Selected"
        user_text = f"{label} customer #{selection.customer_id}"
    return _run_turn(
        db, shop_id=shop_id, conversation_id=conversation_id, now=now, ttl_seconds=ttl_seconds,
        user_text=user_text, source="selection",
        apply=lambda t: t.on_selection(selection), override=language_override, timezone=timezone,
    )


def _conversation_of_action(db: Session, shop_id: int, action_id: int) -> int:
    conversation_id = db.scalar(
        select(PendingAction.conversation_id).where(
            PendingAction.id == action_id, PendingAction.shop_id == shop_id
        )
    )
    db.rollback()
    if conversation_id is None:
        raise NotFoundError("ACTION_NOT_FOUND", f"Pending action {action_id} was not found.")
    return int(conversation_id)


def handle_confirm(db: Session, shop_id: int, action_id: int, now: datetime, ttl_seconds: int) -> TurnResult:
    conversation_id = _conversation_of_action(db, shop_id, action_id)
    return _run_turn(
        db, shop_id=shop_id, conversation_id=conversation_id, now=now, ttl_seconds=ttl_seconds,
        user_text="[Confirm]", source="button", apply=lambda t: t.on_confirm_button(action_id),
    )


def handle_cancel(db: Session, shop_id: int, action_id: int, now: datetime, ttl_seconds: int) -> TurnResult:
    conversation_id = _conversation_of_action(db, shop_id, action_id)
    return _run_turn(
        db, shop_id=shop_id, conversation_id=conversation_id, now=now, ttl_seconds=ttl_seconds,
        user_text="[Cancel]", source="button", apply=lambda t: t.on_cancel_button(action_id),
    )


def _conversation_of_purchase(db: Session, shop_id: int, action_id: int) -> int:
    conversation_id = db.scalar(
        select(PendingPurchase.conversation_id).where(
            PendingPurchase.id == action_id, PendingPurchase.shop_id == shop_id
        )
    )
    db.rollback()
    if conversation_id is None:
        raise NotFoundError("ACTION_NOT_FOUND", f"Pending purchase {action_id} was not found.")
    return int(conversation_id)


def handle_purchase_confirm(
    db: Session, shop_id: int, action_id: int, now: datetime, ttl_seconds: int, timezone: str = DEFAULT_TIMEZONE
) -> TurnResult:
    """Round 3: the Confirm button on a purchase preview (pending_purchases ids only)."""
    conversation_id = _conversation_of_purchase(db, shop_id, action_id)
    return _run_turn(
        db, shop_id=shop_id, conversation_id=conversation_id, now=now, ttl_seconds=ttl_seconds,
        user_text="[Confirm]", source="button", apply=lambda t: t.on_purchase_confirm_button(action_id),
        timezone=timezone,
    )


def handle_purchase_cancel(
    db: Session, shop_id: int, action_id: int, now: datetime, ttl_seconds: int, timezone: str = DEFAULT_TIMEZONE
) -> TurnResult:
    conversation_id = _conversation_of_purchase(db, shop_id, action_id)
    return _run_turn(
        db, shop_id=shop_id, conversation_id=conversation_id, now=now, ttl_seconds=ttl_seconds,
        user_text="[Cancel]", source="button", apply=lambda t: t.on_purchase_cancel_button(action_id),
        timezone=timezone,
    )


def _conversation_of_expense(db: Session, shop_id: int, action_id: int) -> int:
    conversation_id = db.scalar(
        select(PendingExpense.conversation_id).where(PendingExpense.id == action_id, PendingExpense.shop_id == shop_id)
    )
    db.rollback()
    if conversation_id is None:
        raise NotFoundError("ACTION_NOT_FOUND", f"Pending expense {action_id} was not found.")
    return int(conversation_id)


def handle_expense_confirm(
    db: Session, shop_id: int, action_id: int, now: datetime, ttl_seconds: int, timezone: str = DEFAULT_TIMEZONE
) -> TurnResult:
    """Round 3 Module 3: the Confirm button on an expense preview (pending_expenses ids only)."""
    conversation_id = _conversation_of_expense(db, shop_id, action_id)
    return _run_turn(
        db, shop_id=shop_id, conversation_id=conversation_id, now=now, ttl_seconds=ttl_seconds,
        user_text="[Confirm]", source="button", apply=lambda t: t.on_expense_confirm_button(action_id),
        timezone=timezone,
    )


def handle_expense_cancel(
    db: Session, shop_id: int, action_id: int, now: datetime, ttl_seconds: int, timezone: str = DEFAULT_TIMEZONE
) -> TurnResult:
    conversation_id = _conversation_of_expense(db, shop_id, action_id)
    return _run_turn(
        db, shop_id=shop_id, conversation_id=conversation_id, now=now, ttl_seconds=ttl_seconds,
        user_text="[Cancel]", source="button", apply=lambda t: t.on_expense_cancel_button(action_id),
        timezone=timezone,
    )


# --- Read model ----------------------------------------------------------------------------


def turns_of(db: Session, conversation_id: int) -> list[ConversationTurn]:
    rows = db.scalars(
        select(ConversationTurn)
        .where(ConversationTurn.conversation_id == conversation_id)
        .order_by(ConversationTurn.id.desc())
        .limit(TURN_HISTORY)
    )
    return list(reversed(list(rows)))


def live_action(db: Session, conversation: Conversation) -> PendingAction | None:
    action_id = (conversation.state or {}).get("pending_action_id")
    if action_id is None:
        return None
    action = db.get(PendingAction, action_id)
    return action if action is not None and action.status == "pending" else None


def live_purchase(db: Session, conversation: Conversation) -> PendingPurchase | None:
    action_id = (conversation.state or {}).get("pending_purchase_id")
    if action_id is None:
        return None
    action = db.get(PendingPurchase, action_id)
    return action if action is not None and action.status == "pending" else None


def offered_customers(db: Session, shop_id: int, conversation: Conversation) -> list[Customer]:
    offer = (conversation.state or {}).get("offer")
    if not offer:
        return []
    ids = offer["customer_ids"]
    found = {c.id: c for c in db.scalars(select(Customer).where(Customer.shop_id == shop_id, Customer.id.in_(ids)))}
    return [found[i] for i in ids if i in found]


def live_expense(db: Session, conversation: Conversation) -> PendingExpense | None:
    action_id = (conversation.state or {}).get("pending_expense_id")
    if action_id is None:
        return None
    action = db.get(PendingExpense, action_id)
    return action if action is not None and action.status == "pending" else None
