"""The conversation state machine for one turn: sales and customer payments, in English,
Hindi and Telugu (milestones 2A and 2B; cash and udhaar only).

Steps: idle → collecting (customer / amount questions) → identifying (surname, mobile, pick)
→ verifying (namesake) → awaiting_confirmation → idle.

Milestone 2U adds UPI: a sale is cash + UPI + credit, and a repayment is cash or UPI. When the
shopkeeper says an amount was paid without saying how, the step asks "cash or UPI?" (awaiting
"method"); a method is never assumed. A correction while a preview waits ("UPI was 500") updates
the proposal: the old pending action is superseded and a new preview is shown for confirmation.

Milestone 2C adds read-only questions (balance, history, today's summary: identify, answer,
change nothing) and two proposals that pause any task in progress: confirming_alias, and
registering → confirming_registration. A proposal is saved only on an explicit yes, through
customers.add_alias / register_customer with commit=False, in the caller's transaction.

Day 2 (Shop-specific Memory) adds a third proposal, confirming_memory: a product alias to learn
("noodles means Maggi") or aliases to forget ("forget noodles"), saved or removed only on an
explicit yes through products.add_alias / delete_alias and customers.delete_alias with
commit=False. "What do you remember?" is a read-only list. None of this ever confirms a sale,
payment, purchase or expense: a yes while a memory proposal is open answers the proposal only.

A Turn works on a COPY of the stored state, inside the caller's single locked database
transaction. The caller writes the new state with a conditional UPDATE on state_version.
It never writes ledger rows itself: previews use ledger.plan_sale / plan_repayment, and only
pending.confirm (after an explicit yes or Confirm tap) calls the ledger's record functions.
"""

import copy
import dataclasses
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from types import ModuleType
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, DomainError, NotFoundError
from app.modules.assistant import expense_flow, pending, pending_expenses, pending_purchases, purchase_flow
from app.modules.assistant import replies as r
from app.modules.assistant import sale_lines as chat_lines
from app.modules.assistant import brain_answers, stock_answers
from app.modules.assistant.nlu import lexicon as lx
from app.modules.assistant.nlu.confirm import classify
from app.modules.assistant.nlu.grounding import (
    HOLD,
    Evidence,
    SaleAmounts,
    answer_paid,
    answer_remainder,
    answer_repayment,
    answer_total,
    apply_method,
    ground_repayment,
    ground_sale,
    resolve,
    resolve_repayment,
    said_method,
)
from app.modules.assistant.nlu.roles import assign_roles
from app.modules.assistant.nlu.requests import (
    STOCK_QUERIES,
    AliasRequest,
    MemoryRequest,
    ProductAliasRequest,
    QueryRequest,
    RegisterRequest,
    is_command_alias,
    name_run,
    surname_answer,
    understand,
)
from app.modules.assistant.nlu.rules import Parsed, capitalize, extract_name
from app.modules.customers.models import Customer, CustomerAlias
from app.modules.customers.normalize import (
    normalize_mobile,
    normalize_name_key,
    validate_canonical_name,
    validate_name,
)
from app.modules.customers.schemas import CustomerBrief, CustomerCreate, IdentifyRequest
from app.modules.customers.service import (
    add_alias,
    customer_with_mobile,
    delete_alias as delete_customer_alias,
    customers_named,
    full_name_duplicate_ids,
    get_customer,
    identify_customer,
    register_customer,
    same_full_name_customers,
    transliteration_proposals,
)
from app.modules.inventory.lines import LineSpec
from app.modules.ledger import service as ledger
from app.modules.ledger.models import LedgerTransaction
from app.modules.memory import service as memory
from app.modules.products import service as products
from app.modules.products.models import Product, ProductAlias
from app.modules.products.normalize import product_key, validate_product_name
from app.modules.reports.service import business_date, daily_summary

MAX_RETRIES = 2
# The sale / repayment / expense question is asked at most three times in a row, then dropped.
MAX_CLARIFY_ASKS = 3
_WALK_IN_WORDS = frozenset({"walk", "walkin", "counter", "nobody", "none", "కౌంటర్", "काउंटर", "बिना"})
SELECTION_TYPES = ("candidate", "suggestion", "verify_namesake")
PROPOSAL_TYPES = ("remember_alias", "confirm_registration")
# Read-only tasks: identify the customer, answer, and change nothing.
QUERY_KINDS = ("balance", "history", "earnings", "sold_by")
# Alias and registration proposals. They pause any task in progress, which resumes afterwards.
SIDE_STEPS = ("confirming_alias", "registering", "confirming_registration", "confirming_memory")
# Day 2: Shop-specific Memory proposals (kept in state["proposal"], confirmed by a typed yes only:
# the API shows no card for them, so the Round 2 cards and the frontend are unchanged).
MEMORY_KINDS = ("product_alias", "forget")
MEMORY_LIST_LIMIT = 10  # memories written in the chat message (each kind)
HISTORY_LIMIT = 10  # rows returned in a history result
HISTORY_TEXT_LIMIT = 5  # rows written in the chat message


def initial_state() -> dict[str, Any]:
    return {
        "step": "idle",
        "task": None,
        "offer": None,
        "pending_action_id": None,
        "pending_purchase_id": None,  # Round 3: a purchase preview (pending_purchases table)
        "pending_expense_id": None,  # Round 3 Module 3: an expense preview (pending_expenses table)
        "proposal": None,  # an alias or registration waiting for confirmation (2C)
        "resume": None,  # the step to return to after a proposal
        "last_customer_id": None,  # who "him" / "her" refers to
        "typed_spelling": None,  # the spelling typed before a suggestion tap
        # Day 2 (D-03): the details of "Paid 200 for transport" while the chat asks "an expense, or
        # a customer's payment?". Kept for exactly one turn; older states without the key work.
        "clarify": None,
    }


@dataclass
class Selection:
    offer_id: str
    type: str
    customer_id: int | None = None  # None for a registration proposal or a "No" tap


def _identify_request(
    *, first_name: str, last_name: str | None = None, mobile: str | None = None
) -> IdentifyRequest:
    """Words from a chat message, not an API body, so the API's length limits are not applied: a
    25-digit "mobile" must get the normal "not a valid mobile" reply (INVALID_MOBILE) and an
    over-long name the normal "not found", not crash the turn."""
    return IdentifyRequest.model_construct(first_name=first_name, last_name=last_name, mobile=mobile)


@dataclass
class Turn:
    db: Session
    shop_id: int
    conversation_id: int
    now: datetime
    ttl_seconds: int
    state: dict[str, Any]
    next_version: int
    language: str = "en"
    timezone: str = "Asia/Kolkata"  # the business day for "today"
    # Actions whose confirmation was rejected by the ledger in an earlier attempt of this turn.
    failures: dict[int, DomainError] = field(default_factory=dict)
    # The same, for pending purchases (a separate table, so a separate id space).
    purchase_failures: dict[int, DomainError] = field(default_factory=dict)
    # The same, for pending expenses (Module 3).
    expense_failures: dict[int, DomainError] = field(default_factory=dict)
    messages: list[str] = field(default_factory=list)
    transaction: LedgerTransaction | None = None
    balance_paise: int | None = None
    replayed: bool = False
    # Round 3: the purchase saved (or replayed) by this turn. Kept apart from `transaction`.
    purchase: Any = None
    purchase_replayed: bool = False
    # Round 3 Module 3: the expense saved (or replayed) by this turn.
    expense: Any = None
    expense_replayed: bool = False
    # A read-only answer (balance, history or today's summary), computed from the ledger.
    result: dict[str, Any] | None = None
    # Raised by the service AFTER commit (the turn's changes are kept).
    after_commit_error: DomainError | None = None

    def __post_init__(self) -> None:
        state = copy.deepcopy(self.state) if self.state else initial_state()
        if "sale" in state and "task" not in state:  # stored by milestone 2A
            task = state.pop("sale")
            if task is not None:
                task.setdefault("kind", "sale")
            state["task"] = task
        for key, value in initial_state().items():  # states stored before milestone 2C
            state.setdefault(key, value)
        self.state = state

    # --- helpers -------------------------------------------------------------------------

    @property
    def t(self) -> ModuleType:
        return r.locale(self.language)

    def say(self, text: str) -> None:
        self.messages.append(text)

    @property
    def task(self) -> dict[str, Any] | None:
        return self.state.get("task")

    @property
    def is_payment(self) -> bool:
        return bool(self.task and self.task["kind"] == "repayment")

    @property
    def is_purchase(self) -> bool:
        return bool(self.task and self.task["kind"] == "purchase")

    @property
    def is_expense(self) -> bool:
        return bool(self.task and self.task["kind"] == "expense")

    @property
    def has_preview(self) -> bool:
        """A sale / repayment, purchase or expense preview is open (at most one of them)."""
        return any(
            self.state.get(key) is not None for key in ("pending_action_id", "pending_purchase_id", "pending_expense_id")
        )

    @property
    def is_query(self) -> bool:
        return bool(self.task and self.task["kind"] in QUERY_KINDS)

    def _reset(self) -> None:
        self.state.update(
            step="idle", task=None, offer=None, pending_action_id=None, pending_purchase_id=None, pending_expense_id=None
        )

    def _offer(self, kind: str, customer_ids: list[int], **extra: Any) -> None:
        self.state["offer"] = {
            "offer_id": f"{self.conversation_id}-{self.next_version}",
            "type": kind,
            "customer_ids": customer_ids,
            **extra,
        }

    def _amounts(self) -> SaleAmounts:
        assert self.task is not None
        return SaleAmounts.from_dict(self.task["amounts"])

    def _store_amounts(self, amounts: SaleAmounts) -> None:
        assert self.task is not None
        self.task["amounts"] = amounts.to_dict()

    # --- entry points ----------------------------------------------------------------------

    def on_text(self, parsed: Parsed) -> None:
        self.state["offer"] = None  # any new turn invalidates the cards on screen
        decision = classify(parsed.raw)
        step = self.state["step"]
        if (
            parsed.fallback_request is not None
            and parsed.request is None
            and step == "idle"
            and self.task is None
            and not self.has_preview
            and not self.state.get("clarify")
        ):
            # An off-script question the LLM matched to one of the read-only questions
            # (nlu/llm.py). Only with nothing in progress, so it never replaces an answer.
            parsed = dataclasses.replace(parsed, request=parsed.fallback_request, intent="query", extractor="rules+llm")
        request = parsed.request

        if step in SIDE_STEPS:
            if self._side_text(parsed, decision):
                return
            step = self.state["step"]  # the proposal was dropped; handle the message normally

        clarify = self.state.get("clarify")
        self.state["clarify"] = None  # one turn only: any other message drops the question
        if decision == "cancel" or (decision == "no" and step != "idle"):
            self._cancel_everything()
            return
        if clarify and self._clarify_answer(parsed, clarify):
            return
        if step == "awaiting_confirmation" and decision == "yes":
            if self.state.get("pending_purchase_id") is not None:
                purchase_flow.confirm(self, self.state["pending_purchase_id"])
            elif self.state.get("pending_expense_id") is not None:
                expense_flow.confirm(self, self.state["pending_expense_id"])
            else:
                self._confirm(self.state["pending_action_id"])
            return
        if isinstance(request, (AliasRequest, RegisterRequest)):
            self._begin_side(request)
            return
        if isinstance(request, MemoryRequest) and request.kind == "list":
            # Day 2: "What do you remember?" is read-only and leaves any entry in progress as it was.
            self._memory_list()
            if self.task is not None or self.has_preview:
                self._reprompt()
            return
        if isinstance(request, (ProductAliasRequest, MemoryRequest)):
            self._begin_side(request)  # Day 2: learn or forget, only after an explicit yes
            return
        if parsed.intent == "purchase":
            # Round 3 Module 2: explicit purchase words start a chat purchase (purchase_flow.py).
            # Like a new sale request, it replaces any entry in progress or open preview.
            purchase_flow.start(self, parsed)
            return
        if parsed.intent == "expense":
            # Round 3 Module 3: explicit expense words start a chat expense (expense_flow.py).
            # Like a new sale or purchase, it replaces any entry in progress or open preview. While
            # an expense is being collected, "rent" is the answer to "what was it for?", not a new
            # expense; only a message with both a category and an amount starts again.
            if self.is_expense and step == "collecting" and not expense_flow.is_complete_request(parsed):
                expense_flow.answer(self, parsed)
            elif (
                self.is_expense
                and step == "awaiting_confirmation"
                and not expense_flow.is_complete_request(parsed)
                and expense_flow.correct(self, parsed)
            ):
                pass  # Day 2: "it was electricity" corrects the preview; "electricity 500" starts anew
            else:
                expense_flow.start(self, parsed)
            return
        if parsed.intent == "ambiguous":
            if self.is_query and not self.has_preview:
                self._reset()  # a read-only question in progress has nothing to lose: start afresh
            if parsed.clarify == "expense_or_payment" and self.task is None and not self.has_preview:
                # Day 2 (D-03): "Paid 200 for transport". Ask the one question that decides it;
                # nothing starts and nothing is saved. With an entry or preview open, the general
                # reply below keeps it as it is.
                if self._registered_clarify_name(parsed):
                    # "Auto paid 200" and "Auto" is a registered customer (exact match): the Round 2
                    # reading wins. Identity rules still apply (several matches are offered, never
                    # picked), and cash or UPI is still asked (D-01).
                    self._start(dataclasses.replace(
                        parsed, intent="repayment", clarify=None, clarify_name=None,
                        first_name=parsed.clarify_name.split()[0],
                        last_name=" ".join(parsed.clarify_name.split()[1:2]) or None,
                    ))
                    return
                self._ask_expense_or_payment(parsed)
                return
            # Round 3 Module 2 (L2): a message with mixed sale / purchase / expense signals is never
            # turned into a sale. Nothing starts and nothing is saved; any entry in progress is kept
            # and its question asked again.
            self.say(self.t.AMBIGUOUS_ENTRY)
            self._reprompt()
            return
        if isinstance(request, QueryRequest) and request.kind == "brain":
            # Day 2, Phase 3: a whole-shop question (Business Brain), answered at once from the
            # existing reports; changes nothing and leaves any entry in progress as it was.
            brain_answers.answer(self, request)
            if self.task is not None or self.has_preview:
                self._reprompt()
            return
        if isinstance(request, QueryRequest) and request.kind in STOCK_QUERIES:
            # Round 3 Module 1: a stock question is answered at once, changes nothing, and leaves
            # any sale or payment in progress exactly as it was.
            stock_answers.answer(self, request)
            if self.task is not None or self.has_preview:
                self._reprompt()
            return
        if isinstance(request, QueryRequest):
            if self.task is None and not self.has_preview:
                self._start_query(request)
            else:
                self._inline_query(request)
            return
        if step == "awaiting_confirmation":
            if self._is_new_request(parsed):
                self._supersede_pending()
                self._start(parsed)
            elif self.is_expense:
                if not expense_flow.correct(self, parsed):  # Day 2: expense corrections
                    self.say(self._confirm_reask())
            elif self.is_purchase or not self._correct(parsed):  # corrections: sales / payments
                self.say(self._confirm_reask())
            return
        if self.task is not None and step != "idle":
            if self._is_new_request(parsed):
                self._start(parsed)
            else:
                self._answer(parsed)
            return
        self._route(parsed)

    # --- Day 2 (D-03): "an expense, or a customer's payment?" ----------------------------------

    def _registered_clarify_name(self, parsed: Parsed) -> bool:
        """Whether the set-aside name ("Auto") is an active customer's first name or verified alias,
        by exact normalized match only (never phonetic)."""
        if not parsed.clarify_name:
            return False
        key = normalize_name_key(parsed.clarify_name.split()[0])
        return bool(customers_named(self.db, self.shop_id, "first", key))

    def _ask_expense_or_payment(self, parsed: Parsed) -> None:
        categories = expense_flow.categories_said(parsed)
        category = categories.pop() if len(categories) == 1 else None
        amount = parsed.money[0].paise if len(parsed.money) == 1 and parsed.money[0].paise > 0 else None
        self.state["clarify"] = {
            "kind": "expense_or_payment",
            # The message as said, so a "sale" or "repayment" answer can start that Round 2 flow
            # with the same amounts (it is already stored as the conversation's turn).
            "text": parsed.raw,
            "asks": 1,
            "category": category,
            "amount_paise": amount,
            "paid_method": said_method(parsed) if amount is not None else None,
        }
        label = self.t.EXPENSE_CATEGORIES.get(category, "") if category else ""
        self.say(self.t.expense_or_payment(r.rupees, amount, label))

    def _clarify_answer(self, parsed: Parsed, clarify: dict[str, Any]) -> bool:
        """The answer to "a sale, a repayment, or an expense?". Exactly one of the three continues
        that flow with the amounts already said; the customer and cash / UPI are then asked as usual
        (never guessed). An answer that picks none or several ("customer", "hmm") asks again, at
        most twice. A new request, a question or an amount is handled as usual and the question is
        dropped."""
        if self.state["step"] != "idle" or self.task is not None or self.has_preview or parsed.money:
            return False
        # "sale" and "payment" are filler elsewhere; here they are answers.
        words = set(parsed.words) - (lx.FILLER - lx.CLARIFY_ANSWER_WORDS)
        picked = [
            kind
            for kind, answers in (
                ("expense", lx.EXPENSE_ANSWER_WORDS),
                ("sale", lx.SALE_ANSWER_WORDS),
                ("repayment", lx.REPAYMENT_ANSWER_WORDS),
            )
            if words & answers
        ]
        if words and len(picked) == 1 and words <= lx.CLARIFY_ANSWER_WORDS - lx.CUSTOMER_ANSWER_WORDS:
            if picked[0] == "expense":
                expense_flow.start_with(
                    self,
                    category=clarify.get("category"),
                    amount_paise=clarify.get("amount_paise"),
                    paid_method=clarify.get("paid_method"),
                )
            else:
                # The Round 2 flow, from the message as said: its amounts and any method said, no
                # customer (the "for transport" name was set aside and is never a customer here).
                said = understand(clarify.get("text") or "")
                self._start(dataclasses.replace(
                    said, intent=picked[0], first_name=None, last_name=None, walk_in=False,
                    clarify=None, clarify_name=None,
                ))
            return True
        unclear = len(picked) > 1 or words <= lx.CLARIFY_ANSWER_WORDS or (
            parsed.request is None and parsed.intent in ("unknown", "greeting")
        )
        if not unclear:
            return False
        if clarify.get("asks", 1) >= MAX_CLARIFY_ASKS:
            self.say(self.t.START_OVER)  # never guessed: the shopkeeper says it again
            return True
        self.state["clarify"] = {**clarify, "asks": clarify.get("asks", 1) + 1}
        label = self.t.EXPENSE_CATEGORIES.get(clarify["category"], "") if clarify.get("category") else ""
        self.say(self.t.DIDNT_UNDERSTAND)
        self.say(self.t.expense_or_payment(r.rupees, clarify.get("amount_paise"), label))
        return True

    def on_selection(self, selection: Selection) -> None:
        offer = self.state.get("offer")
        self.state["offer"] = None
        stale = ConflictError(
            "SELECTION_STALE", "These choices are out of date. Please look at the latest message."
        )
        if not offer or offer["offer_id"] != selection.offer_id:
            raise stale
        if offer["type"] in PROPOSAL_TYPES:
            # Yes / No on an alias or registration proposal card.
            if self.state.get("proposal") is None or self.state["step"] not in SIDE_STEPS:
                raise stale
            if selection.type == "decline":
                self._decline_proposal()
                return
            if selection.type != offer["type"] or (
                offer["customer_ids"] and selection.customer_id not in offer["customer_ids"]
            ):
                raise DomainError("SELECTION_NOT_OFFERED", "That was not one of the choices offered.")
            self._accept_proposal()
            return
        if self.task is None:
            raise stale
        if (
            offer["type"] != selection.type
            or selection.customer_id is None
            or selection.customer_id not in offer["customer_ids"]
        ):
            raise DomainError(
                "SELECTION_NOT_OFFERED",
                "That customer was not one of the choices offered.",
                details={"customer_id": selection.customer_id},
            )
        customer = get_customer(self.db, self.shop_id, selection.customer_id)
        if not customer.is_active:
            raise DomainError("CUSTOMER_INACTIVE", "That customer is inactive.")
        task = self.task
        hint = None
        if selection.type in ("candidate", "suggestion"):
            # An explicit tap. A suggestion tap selects this customer for this task only; no
            # alias is saved (remembering spellings is a separate, confirmed step).
            task.update(
                customer_id=customer.id,
                first_name=customer.first_name,
                last_name=customer.last_name,
                identity_confirmed=False,
                awaiting=None,
            )
            if selection.type == "suggestion":
                hint = self._note_typed_spelling(customer, offer.get("typed") or {})
        else:  # verify_namesake
            if task.get("customer_id") != customer.id:
                raise DomainError("SELECTION_NOT_OFFERED", "That customer was not the one to verify.")
            task["identity_confirmed"] = True
        self._advance()
        if hint:
            self.say(self.t.remember_hint(hint))

    def on_confirm_button(self, action_id: int) -> None:
        self.state["offer"] = None
        self._confirm(action_id, from_button=True)

    def on_purchase_confirm_button(self, action_id: int) -> None:
        self.state["offer"] = None
        purchase_flow.confirm(self, action_id, from_button=True)

    def on_purchase_cancel_button(self, action_id: int) -> None:
        purchase_flow.cancel_button(self, action_id)

    def on_expense_confirm_button(self, action_id: int) -> None:
        self.state["offer"] = None
        expense_flow.confirm(self, action_id, from_button=True)

    def on_expense_cancel_button(self, action_id: int) -> None:
        expense_flow.cancel_button(self, action_id)

    def on_cancel_button(self, action_id: int) -> None:
        self.state["offer"] = None
        action = pending.get_action(self.db, self.shop_id, action_id)
        if action.status == "confirmed":
            raise ConflictError(
                "ACTION_CONFIRMED",
                "This was already saved. Use Reverse on the ledger or history screen to correct it.",
            )
        if not pending.cancel(self.db, action_id, self.now):
            raise pending.not_pending_error(action)
        if self.state.get("pending_action_id") == action_id:
            self._reset()
        self.say(self.t.CANCELLED)

    # --- routing -------------------------------------------------------------------------

    def _route(self, parsed: Parsed) -> None:
        if parsed.intent in ("sale", "repayment"):
            self._start(parsed)
        else:  # a question nlu/requests.py could not read, a greeting, or anything else
            self.say(self.t.HELP)

    @staticmethod
    def _is_new_request(parsed: Parsed) -> bool:
        """A complete new request (a name or walk-in, plus amounts or sale/payment words), not an answer."""
        words = set(parsed.words)
        return parsed.intent in ("sale", "repayment") and (parsed.first_name is not None or parsed.walk_in) and (
            bool(parsed.money) or bool(words & (lx.SALE_WORDS | lx.REPAYMENT_WORDS))
        )

    def _cancel_everything(self) -> None:
        action_id = self.state.get("pending_action_id")
        purchase_id = self.state.get("pending_purchase_id")
        had_work = self.task is not None or self.has_preview
        if action_id is not None:
            pending.cancel(self.db, action_id, self.now)
        if purchase_id is not None:
            pending_purchases.cancel(self.db, purchase_id, self.now)
        if self.state.get("pending_expense_id") is not None:
            pending_expenses.cancel(self.db, self.state["pending_expense_id"], self.now)
        self._reset()
        self.say(self.t.CANCELLED if had_work else self.t.NOTHING_TO_CANCEL)

    def _supersede_pending(self) -> None:
        # Every table: a conversation has at most one open preview (sale, repayment, purchase, expense).
        replaced = pending.supersede_live(self.db, conversation_id=self.conversation_id, now=self.now)
        replaced += pending_purchases.supersede_live(self.db, conversation_id=self.conversation_id, now=self.now)
        replaced += pending_expenses.supersede_live(self.db, conversation_id=self.conversation_id, now=self.now)
        if replaced:
            self.say(self.t.SUPERSEDED)
        self.state["pending_action_id"] = None
        self.state["pending_purchase_id"] = None
        self.state["pending_expense_id"] = None

    # --- task flow ------------------------------------------------------------------------

    def _start(self, parsed: Parsed) -> None:
        kind = "repayment" if parsed.intent == "repayment" else "sale"
        if kind == "sale" and chat_lines.unit_price_said(parsed):
            # Round 3 Module 2 (L3): "3 packets for 15 each" gives a unit price, not the total.
            # Never take it as the total and never multiply on the shopkeeper's behalf: ask.
            amounts = SaleAmounts(upi=parsed.upi, unclear=True)
        elif kind == "sale":
            amounts = ground_sale(parsed, walk_in=parsed.walk_in)
        else:
            amounts = ground_repayment(parsed)
        self.state["task"] = {
            "kind": kind,
            "first_name": parsed.first_name,
            "last_name": parsed.last_name,
            "name_before": parsed.name_before,
            "mobile": parsed.phone,
            "walk_in": parsed.walk_in and kind == "sale",
            "customer_id": None,
            "identity_confirmed": False,
            "awaiting": None,
            "retries": 0,
            "amounts": amounts.to_dict(),
        }
        if kind == "sale":
            # Round 3 Module 2: one exactly named product and one quantity add a product line.
            line = chat_lines.line_from(self.db, self.shop_id, parsed)
            if line is not None:
                self.state["task"]["line"] = line
        self._advance()

    def _retry(self) -> None:
        assert self.task is not None
        self.task["retries"] = self.task.get("retries", 0) + 1
        if self.task["retries"] > MAX_RETRIES:
            self._reset()
            self.say(self.t.START_OVER)
        else:
            self.say(self.t.DIDNT_UNDERSTAND)
            self._advance()

    def _answer(self, parsed: Parsed) -> None:
        task = self.task
        assert task is not None
        if self.is_purchase:
            purchase_flow.answer(self, parsed)
            return
        if self.is_expense:
            expense_flow.answer(self, parsed)
            return
        awaiting = task.get("awaiting")
        words = set(parsed.words)

        if awaiting == "customer":
            if parsed.phone and parsed.first_name is None:
                # A mobile number alone identifies the customer (exact, within this shop).
                task.update(first_name=None, last_name=None, mobile=parsed.phone)
            elif words & _WALK_IN_WORDS or parsed.walk_in:
                if self.is_query:
                    self._retry()
                    return
                if self.is_payment:
                    self.say(self.t.PAYMENT_NEEDS_CUSTOMER)
                    self._retry()
                    return
                task["walk_in"] = True
                amounts = self._amounts()
                paid = {"cash", "upi", HOLD} & set(amounts.fields)
                if "total" in amounts.fields and not paid and len(amounts.mentioned) <= 1:
                    # A walk-in sale is paid in full; how (cash or UPI) is asked next.
                    amounts.fields[HOLD] = Evidence(amounts.fields["total"].paise, "structural", "walk-in sale")
                    self._store_amounts(amounts)
            else:
                names = extract_name(parsed.tokens)
                if not names:
                    self._retry()
                    return
                task["first_name"] = capitalize(names[0])
                task["last_name"] = capitalize(names[1]) if len(names) > 1 else None
        elif awaiting == "surname":
            names = [w for w in parsed.words if w not in lx.STOP][:2]
            if not names:
                self._retry()
                return
            task["last_name"] = capitalize(" ".join(names))
        elif awaiting == "mobile":
            digits = re.sub(r"\D", "", parsed.raw)
            if len(digits) < 10:
                self._retry()
                return
            task["mobile"] = digits
        elif awaiting in ("total", "paid", "cash", "method", "repayment", "remainder"):
            # ("cash" is how a state stored before 2U asked for the amount paid now.)
            amounts = self._amounts()
            if awaiting == "total":
                evidence = answer_total(parsed)
                if evidence is None:
                    self._retry()
                    return
                amounts.fields["total"] = evidence
            elif awaiting in ("paid", "cash"):
                updates = answer_paid(parsed, amounts)
                if updates is None:
                    self._retry()
                    return
                amounts.fields.update(updates)
            elif awaiting == "remainder":
                # The unpaid rest of a sale the LLM helped read (2D): udhaar only if the
                # shopkeeper says so.
                detail = task.get("method_for") or {}
                remainder = int(detail.get("amount_paise", 0))
                choice = answer_remainder(parsed)
                # An amount in the reply must be exactly the unpaid rest ("cash 300"); any other
                # amount ("cash 100", "100 udhaar") would be silently dropped, so ask again.
                if choice is None or any(m.paise != remainder for m in parsed.money):
                    self._retry()
                    return
                if choice == "credit":
                    amounts.fields["credit"] = Evidence(remainder, "answer", parsed.raw)
                else:
                    apply_method(amounts, choice, detail, parsed.raw)  # type: ignore[arg-type]
                task["method_for"] = None
            elif awaiting == "method":
                method = said_method(parsed)
                # Bug 13: an amount in the reply must be exactly the amount asked about ("cash
                # 200" for ₹200); any other amount ("cash 100") was silently dropped, so ask again.
                if self.is_payment:
                    asked = amounts.fields["repayment"].paise if "repayment" in amounts.fields else None
                else:
                    asked = int((task.get("method_for") or {}).get("amount_paise", 0))
                if method is None or any(m.paise != asked for m in parsed.money):
                    self._retry()
                    return
                if self.is_payment:
                    amounts.method, amounts.method_text = method, parsed.raw
                else:
                    apply_method(amounts, method, task.get("method_for") or {}, parsed.raw)
                task["method_for"] = None
            else:  # repayment amount
                evidence, method = answer_repayment(parsed)
                if evidence is None:
                    self._retry()
                    return
                amounts.fields["repayment"] = evidence
                if method is not None:
                    amounts.method, amounts.method_text = method, parsed.raw
            self._store_amounts(amounts)
        else:
            self._route(parsed)
            return
        task["awaiting"] = None
        self._advance()

    def _identify(self) -> bool:
        """Resolve the customer, or ask / offer cards. True when a customer id is known."""
        task = self.task
        assert task is not None
        if not task.get("first_name") and task.get("mobile"):
            return self._identify_by_mobile()
        if not task.get("first_name"):
            if self.is_query:
                prompt = self.t.ASK_WHICH_CUSTOMER
            else:
                prompt = self.t.ASK_PAYER if self.is_payment else self.t.ASK_CUSTOMER
            self._ask("collecting", "customer", prompt)
            return False
        # A three-word name ("Ramesh Ramesh Seth"): tried once, by exact match only, before the
        # two-word reading. One unique customer or nothing; never a suggestion.
        before = task.pop("name_before", None)
        if before and task.get("last_name") and not task.get("mobile"):
            for first, last in (
                (before, f"{task['first_name']} {task['last_name']}"),
                (f"{before} {task['first_name']}", task["last_name"]),
            ):
                try:
                    whole = identify_customer(
                        self.db, self.shop_id, _identify_request(first_name=first, last_name=last)
                    )
                except DomainError:
                    continue
                if whole.status == "matched" and whole.customer is not None:
                    task["customer_id"] = whole.customer.id
                    task["first_name"], task["last_name"] = whole.customer.first_name, whole.customer.last_name
                    return True
        try:
            found = identify_customer(
                self.db,
                self.shop_id,
                _identify_request(
                    first_name=task["first_name"], last_name=task.get("last_name"), mobile=task.get("mobile")
                ),
            )
        except DomainError as exc:
            task["mobile"] = None
            self.say(r.error(self.language, exc.code, exc.details))
            self._ask("identifying", "mobile", "")
            return False
        if found.status == "matched" and found.customer is not None:
            task["customer_id"] = found.customer.id
            task["first_name"], task["last_name"] = found.customer.first_name, found.customer.last_name
            return True
        if found.status == "needs_surname":
            self._offer("candidate", [c.id for c in found.candidates])
            self._ask("identifying", "surname", self.t.ask_surname(task["first_name"], len(found.candidates)))
            return False
        if found.status == "needs_mobile":
            full = f"{task['first_name']} {task['last_name']}"
            self._offer("candidate", [c.id for c in found.candidates])
            message = self.t.pick_from_list(full) if found.requires_explicit_selection else self.t.ask_mobile(full)
            self._ask("identifying", "mobile", message)
            return False
        detail = found.not_found_at or "first_name"
        if found.suggestions and detail in ("first_name", "last_name"):
            # Possible matches by spelling or sound: shown as cards, never selected for the shopkeeper.
            # The typed spelling is kept so the shopkeeper can later ask to remember it (2C).
            typed = {"first": task["first_name"], "last": task.get("last_name"), "detail": detail}
            self._offer("suggestion", [c.id for c in found.suggestions], typed=typed)
            self.say(self.t.suggestions(task["first_name"] if detail == "first_name" else f"{task['first_name']} {task['last_name']}"))
        else:
            self.say(self.t.not_found(detail, task["first_name"], task.get("last_name")))
        if detail == "first_name":
            task.update(first_name=None, last_name=None, mobile=None)
            self._ask("identifying", "customer", "")
        elif detail == "last_name":
            task["last_name"] = None
            self._ask("identifying", "surname", "")
        else:
            task["mobile"] = None
            self._ask("identifying", "mobile", "")
        return False

    def _advance(self) -> None:
        task = self.task
        assert task is not None
        if self.is_purchase:
            purchase_flow.advance(self)
            return
        if self.is_expense:
            expense_flow.advance(self)
            return

        # 1. Who is the customer? (never guessed; see customers.service.identify_customer)
        if not task["walk_in"] and task["customer_id"] is None and not self._identify():
            return
        if task["customer_id"] is not None:
            self.state["last_customer_id"] = task["customer_id"]

        # Read-only questions are answered as soon as the customer is known.
        if self.is_query:
            self._finish_query()
            return

        # 2. Namesakes must be verified explicitly before anything else.
        if task["customer_id"] is not None and not task["identity_confirmed"]:
            customer = get_customer(self.db, self.shop_id, task["customer_id"])
            if full_name_duplicate_ids(self.db, self.shop_id, customer):
                self._offer("verify_namesake", [customer.id])
                self.state["step"] = "verifying"
                task["awaiting"] = None
                self.say(self.t.verify_namesake(customer.full_name, customer.code, customer.mobile))
                return

        # 3. Amounts: every field grounded, or one question.
        amounts = self._amounts()
        if self.is_payment:
            self._advance_repayment(amounts)
        else:
            self._advance_sale(amounts)

    def _advance_sale(self, amounts: SaleAmounts) -> None:
        task = self.task
        assert task is not None
        resolution = resolve(amounts)
        if resolution.problem:
            self.say(r.error(self.language, resolution.problem, resolution.detail))
            self._reset()
            return
        if resolution.ask:
            if resolution.ask == "total":
                text = self.t.ASK_TOTAL_UNCLEAR if amounts.unclear and not amounts.fields else self.t.ASK_TOTAL
            elif resolution.ask == "method":
                task["method_for"] = resolution.detail
                text = self.t.ask_method(r.rupees, resolution.detail["amount_paise"])
            elif resolution.ask == "remainder":
                task["method_for"] = resolution.detail
                text = self.t.ask_remainder(r.rupees, resolution.detail["amount_paise"])
            else:
                text = self.t.ASK_PAID
            self._ask("collecting", resolution.ask, text)
            return

        f = resolution.fields
        payload = {
            "customer_id": task["customer_id"],
            "total_paise": f["total"].paise,
            "cash_paise": f["cash"].paise,
            "upi_paise": f["upi"].paise,
            "credit_paise": f["credit"].paise if f["credit"].source != "derived" else None,
            "note": None,
            "identity_confirmed": bool(task["identity_confirmed"]),
        }
        line = task.get("line")
        if line:
            # The key is only added for a sale with a product line, so a Round 2 sale's payload
            # is unchanged.
            payload["lines"] = [
                {"product_id": line["product_id"], "quantity_milli": line["quantity_milli"],
                 "line_total_paise": f["total"].paise}
            ]  # fmt: skip
        try:
            plan = ledger.plan_sale(
                self.db,
                self.shop_id,
                customer_id=payload["customer_id"],
                total_paise=payload["total_paise"],
                cash_paise=payload["cash_paise"],
                upi_paise=payload["upi_paise"],
                credit_paise=payload["credit_paise"],
                note=None,
                identity_confirmed=payload["identity_confirmed"],
                lines=[LineSpec(**x) for x in payload["lines"]] if line else None,
            )
        except DomainError as exc:
            self.say(r.error(self.language, exc.code, exc.details))
            self._reset()
            return
        preview = {
            "customer": CustomerBrief.model_validate(plan.customer).model_dump() if plan.customer else None,
            "total_paise": plan.total_paise,
            "cash_paise": plan.cash_paise,
            "upi_paise": plan.upi_paise,
            "credit_paise": plan.credit_paise,
            "balance_before_paise": plan.balance_before_paise,
            "balance_after_paise": plan.balance_after_paise,
        }
        if plan.lines:
            preview["lines"] = [
                {"product": {"id": x.product.id, "code": x.product.code, "name": x.product.name, "unit": x.product.unit},
                 "quantity_milli": x.quantity_milli, "line_total_paise": x.line_total_paise,
                 "track_stock": x.tracked, "stock_before_milli": x.stock_before_milli,
                 "stock_after_milli": x.stock_after_milli}
                for x in plan.lines
            ]  # fmt: skip
        self._hold("sale", payload, preview, {k: v.to_dict() for k, v in f.items()})

    def _advance_repayment(self, amounts: SaleAmounts) -> None:
        task = self.task
        assert task is not None
        resolution = resolve_repayment(amounts)
        if resolution.problem:
            self.say(r.error(self.language, resolution.problem, resolution.detail))
            self._reset()
            return
        if resolution.ask and resolution.ask != "method":
            text = self.t.ASK_REPAYMENT_UNCLEAR if amounts.unclear else self.t.ASK_REPAYMENT
            self._ask("collecting", "repayment", text)
            return

        payment = resolution.fields["repayment"]
        payload = {
            "customer_id": task["customer_id"],
            "amount_paise": payment.paise,
            "method": amounts.method,
            "note": None,
            "identity_confirmed": bool(task["identity_confirmed"]),
        }
        try:
            # Checked before asking cash or UPI, so an amount above the balance is explained
            # first. The method does not change these rules; it is only validated here.
            plan = ledger.plan_repayment(
                self.db,
                self.shop_id,
                customer_id=payload["customer_id"],
                amount_paise=payload["amount_paise"],
                note=None,
                identity_confirmed=payload["identity_confirmed"],
                method=payload["method"] or "cash",
            )
        except DomainError as exc:
            self.say(r.error(self.language, exc.code, exc.details))
            if exc.code == "REPAYMENT_EXCEEDS_BALANCE":
                # Never accepted silently: ask for the correct amount, keeping the customer.
                amounts.fields.pop("repayment", None)
                amounts.mentioned = []
                amounts.unclear = False
                self._store_amounts(amounts)
                self._ask("collecting", "repayment", "")
            else:
                self._reset()
            return
        if resolution.ask == "method":
            # "paid 500" without cash or UPI: ask. Never assumed to be cash.
            self._ask("collecting", "method", self.t.ask_method(r.rupees, payment.paise))
            return
        preview = {
            "customer": CustomerBrief.model_validate(plan.customer).model_dump(),
            "amount_paise": plan.amount_paise,
            "method": plan.method,
            "balance_before_paise": plan.balance_before_paise,
            "balance_after_paise": plan.balance_after_paise,
        }
        self._hold("repayment", payload, preview, {"repayment": payment.to_dict()})

    def _hold(self, kind: str, payload: dict[str, Any], preview: dict[str, Any], evidence: dict[str, Any]) -> None:
        task = self.task
        assert task is not None
        # One open preview per conversation: a purchase or expense preview is replaced too (Round 3).
        replaced = pending_purchases.supersede_live(self.db, conversation_id=self.conversation_id, now=self.now)
        replaced += pending_expenses.supersede_live(self.db, conversation_id=self.conversation_id, now=self.now)
        if replaced:
            self.say(self.t.SUPERSEDED)
        self.state["pending_purchase_id"] = None
        self.state["pending_expense_id"] = None
        action = pending.create(
            self.db,
            shop_id=self.shop_id,
            conversation_id=self.conversation_id,
            kind=kind,
            payload=payload,
            preview=preview,
            evidence=evidence,
            now=self.now,
            ttl_seconds=self.ttl_seconds,
        )
        self.state["pending_action_id"] = action.id
        self.state["step"] = "awaiting_confirmation"
        task["awaiting"] = None
        self.say(r.preview(self.language, kind, preview, evidence))

    def _ask(self, step: str, awaiting: str, message: str) -> None:
        assert self.task is not None
        self.state["step"] = step
        self.task["awaiting"] = awaiting
        if message:
            self.say(message)

    # --- confirmation ----------------------------------------------------------------------

    def _confirm(self, action_id: int | None, *, from_button: bool = False) -> None:
        if action_id is None:
            self.say(self.t.NOTHING_TO_CONFIRM)
            return
        if action_id in self.failures:
            # The ledger rejected it in the previous attempt (rolled back); record the failure.
            error = self.failures[action_id]
            pending.mark_failed(self.db, action_id, error.code, self.now)
            if self.state.get("pending_action_id") == action_id:
                self._reset()
            self.say(r.error(self.language, error.code, error.details))
            return

        outcome = pending.confirm(self.db, self.shop_id, action_id, self.now)
        if outcome.status == "saved":
            self._reset()
            self.transaction = outcome.transaction
            self.balance_paise = outcome.balance_paise
            customer = outcome.transaction.customer if outcome.transaction else None
            if outcome.action.kind == "repayment" and customer is not None:
                method = outcome.transaction.repayment_method if outcome.transaction else None
                self.say(self.t.saved_payment(r.rupees, customer.full_name, outcome.balance_paise, method))
            else:
                self.say(self.t.saved(r.rupees, customer.full_name if customer else None, outcome.balance_paise))
        elif outcome.status == "replayed":
            self.transaction = outcome.transaction
            self.balance_paise = outcome.balance_paise
            self.replayed = True
            if self.state.get("pending_action_id") == action_id:
                self._reset()
            self.say(self.t.ALREADY_SAVED)
        elif outcome.status == "expired":
            if self.state.get("pending_action_id") == action_id:
                self._reset()
            self.say(self.t.EXPIRED)
            if from_button:
                self.after_commit_error = ConflictError("ACTION_EXPIRED", "This preview expired. Nothing was saved.")
        else:  # cancelled / superseded / failed
            if from_button:
                raise pending.not_pending_error(outcome.action)
            self.say(self.t.NOTHING_TO_CONFIRM)

    # --- milestone 2U: corrections to a waiting preview -------------------------------------

    def _correct(self, parsed: Parsed) -> bool:
        """Apply a correction such as "UPI was 500", "cash 300" or "it was UPI" to the sale or
        payment waiting for confirmation. The old preview is superseded (nothing is saved from
        it) and a new one is shown, which needs its own yes. False if this is not a correction."""
        task = self.task
        if task is None or parsed.request is not None or parsed.first_name is not None:
            return False
        amounts = self._amounts()
        if self.is_payment:
            evidence, _ = answer_repayment(parsed)
            method = said_method(parsed)
            if evidence is None and method is None:
                return False
            if evidence is not None:
                old = amounts.fields.get("repayment")
                if old is not None:
                    amounts.forget_mention(old.paise)
                amounts.fields["repayment"] = evidence
            if method is not None:
                amounts.method, amounts.method_text = method, parsed.raw
        else:
            changes: dict[str, Evidence] = {}
            for result in assign_roles(parsed):
                if result.role not in ("total", "cash", "upi", "credit") or result.role in changes:
                    return False
                changes[result.role] = Evidence(result.mention.paise, "answer", result.evidence)
            if not changes:
                method = said_method(parsed)
                if method is None:
                    return False
                other = "upi" if method == "cash" else "cash"
                moving, staying = amounts.fields.get(other), amounts.fields.get(method)
                if moving is None or not moving.paise or (staying is not None and staying.paise):
                    self.say(self.t.CORRECTION_HINT)  # which amount? say it with the amount
                    return True
                changes = {
                    method: Evidence(moving.paise, "answer", f"{moving.text}; {parsed.raw}"),
                    other: Evidence(0, "answer", parsed.raw),
                }
            for name, evidence in changes.items():
                old = amounts.fields.get(name)
                if old is not None:
                    amounts.forget_mention(old.paise)
                amounts.fields[name] = evidence
            credit = amounts.fields.get("credit")
            if "credit" not in changes and credit is not None and credit.source != "derived":
                # A changed payment changes the udhaar: work it out again from the new amounts.
                amounts.forget_mention(credit.paise)
                del amounts.fields["credit"]
        self._store_amounts(amounts)
        if pending.supersede_live(self.db, conversation_id=self.conversation_id, now=self.now):
            self.say(self.t.CORRECTED)
        self.state["pending_action_id"] = None
        self._advance()
        return True

    # --- milestone 2C: identification by mobile ------------------------------------------

    def _identify_by_mobile(self) -> bool:
        task = self.task
        assert task is not None
        try:
            mobile = normalize_mobile(task["mobile"])
        except DomainError as exc:
            task["mobile"] = None
            self.say(r.error(self.language, exc.code, exc.details))
            self._ask("collecting", "customer", "")
            return False
        customer = customer_with_mobile(self.db, self.shop_id, mobile)
        if customer is None or not customer.is_active:
            task["mobile"] = None
            self.say(self.t.mobile_not_found(mobile))
            self._ask("collecting", "customer", "")
            return False
        task.update(
            customer_id=customer.id, first_name=customer.first_name, last_name=customer.last_name, mobile=mobile
        )
        return True

    def _lookup(self, names: list[str], mobile: str | None) -> Customer | None:
        """An exact, unambiguous match only (no suggestions, no picking)."""
        if not names:
            if not mobile:
                return None
            try:
                customer = customer_with_mobile(self.db, self.shop_id, normalize_mobile(mobile))
            except DomainError:
                return None
            return customer if customer is not None and customer.is_active else None
        try:
            found = identify_customer(
                self.db,
                self.shop_id,
                _identify_request(first_name=names[0], last_name=names[1] if len(names) > 1 else None, mobile=mobile),
            )
        except DomainError:
            return None
        return found.customer if found.status == "matched" else None

    # --- milestone 2C: read-only questions --------------------------------------------------
    # Answers come only from the ledger and the daily report. Nothing here writes a business row.

    def _start_query(self, request: QueryRequest) -> None:
        if request.kind == "summary":
            self._summary()
            return
        names = request.names
        self.state["task"] = {
            "kind": request.kind,
            "first_name": capitalize(names[0]) if names else None,
            "last_name": capitalize(names[1]) if len(names) > 1 else None,
            "mobile": request.mobile,
            "walk_in": False,
            "customer_id": None,
            "identity_confirmed": False,
            "awaiting": None,
            "retries": 0,
            "amounts": SaleAmounts().to_dict(),
        }
        self._advance()

    def _inline_query(self, request: QueryRequest) -> None:
        """A question asked while a sale or payment is in progress. That entry is untouched."""
        if request.kind == "summary":
            self._summary()
        else:
            customer = self._lookup(request.names, request.mobile)
            if customer is None:
                self.say(self.t.QUERY_BUSY)
            else:
                self._customer_answer(request.kind, customer.id)
        self._reprompt()

    def _finish_query(self) -> None:
        task = self.task
        assert task is not None
        kind, customer_id = task["kind"], task["customer_id"]
        self._reset()
        self._customer_answer(kind, customer_id)

    def _customer_answer(self, kind: str, customer_id: int) -> None:
        customer, balance, entries = ledger.customer_ledger(self.db, self.shop_id, customer_id)
        brief = CustomerBrief.model_validate(customer).model_dump()
        self.state["last_customer_id"] = customer.id
        if kind == "earnings":
            # No record of a person's earnings exists; never answer with the shop's figures.
            self.say(self.t.earnings_reply(customer.full_name, customer.code, customer.first_name))
            return
        if kind == "sold_by":
            # The shop records only its own sales; never answer with the shop's figures.
            self.say(self.t.sold_by_reply(customer.full_name, customer.code, customer.first_name))
            return
        if kind == "balance":
            self.result = {"type": "balance", "customer": brief, "balance_paise": balance}
            self.say(self.t.balance_reply(r.rupees, customer.full_name, customer.code, balance))
            return
        shown = entries[:HISTORY_LIMIT]
        reversed_by = ledger.reversal_ids_for(self.db, self.shop_id, [tx.id for tx, _ in shown])
        items = [
            {
                "id": tx.id,
                "kind": tx.kind,
                "occurred_at": tx.occurred_at.isoformat(),
                "business_date": business_date(tx.occurred_at, self.timezone).isoformat(),
                "total_paise": tx.total_paise,
                "cash_paise": tx.cash_paise,
                "upi_paise": tx.upi_paise,
                "credit_paise": tx.credit_paise,
                "repayment_paise": tx.repayment_paise,
                "repayment_method": tx.repayment_method,
                "balance_delta_paise": tx.balance_delta_paise,
                "balance_after_paise": after,
                "reverses_id": tx.reverses_id,
                "reversed_by_id": reversed_by.get(tx.id),
            }
            for tx, after in shown
        ]
        self.result = {
            "type": "history",
            "customer": brief,
            "balance_paise": balance,
            "total_count": len(entries),
            "transactions": items,
        }
        lines = [
            self.t.history_header(r.rupees, customer.full_name, customer.code, len(shown), len(entries), balance)
        ]
        for item in items[:HISTORY_TEXT_LIMIT]:
            day = date.fromisoformat(item["business_date"]).strftime("%d/%m/%Y")
            lines.append(r.history_line(self.language, item, day))
        self.say("\n".join(lines))

    def _summary(self) -> None:
        day = business_date(self.now, self.timezone)
        s = daily_summary(self.db, self.shop_id, day, self.timezone)
        data = {
            "type": "summary",
            "date": day.isoformat(),
            "sales_paise": s.net_sales_paise,
            "cash_sales_paise": s.net_cash_sales_paise,
            "upi_sales_paise": s.net_upi_sales_paise,
            "credit_given_paise": s.net_credit_given_paise,
            "repayments_paise": s.net_repayments_paise,
            "cash_repayments_paise": s.net_cash_repayments_paise,
            "upi_repayments_paise": s.net_upi_repayments_paise,
            "cash_collected_paise": s.cash_collected_paise,
            "upi_collected_paise": s.upi_collected_paise,
            "total_collected_paise": s.total_collected_paise,
            "sale_count": s.sale_count,
            "repayment_count": s.repayment_count,
            "reversal_count": s.reversal_count,
            "current_outstanding_paise": s.current_outstanding_paise,
            "customers_with_outstanding": s.customers_with_outstanding,
        }
        self.result = data
        self.say(self.t.summary_reply(r.rupees, day.strftime("%d/%m/%Y"), data))

    def _reprompt(self) -> None:
        """Remind the shopkeeper of the entry still in progress, asking its question again."""
        if self.state["step"] == "awaiting_confirmation":
            self.say(self.t.STILL_WAITING)
            self.say(self._confirm_reask())
        elif self.task is not None and self.state["step"] != "idle":
            self.say(self.t.STILL_WAITING)
            self._advance()

    def _confirm_reask(self) -> str:
        if self.is_purchase:
            return self.t.CONFIRM_REASK_PURCHASE
        if self.is_expense:
            return self.t.CONFIRM_REASK_EXPENSE
        return self.t.CONFIRM_REASK_PAYMENT if self.is_payment else self.t.CONFIRM_REASK

    # --- milestone 2C: proposals (aliases and registration) --------------------------------
    # A proposal lives in the conversation state and is saved only by an explicit yes (typed or
    # tapped), inside this turn's single transaction. Any sale or payment in progress keeps its
    # task and pending action, and resumes when the proposal is accepted or declined.

    def _begin_side(self, request: AliasRequest | RegisterRequest | ProductAliasRequest | MemoryRequest) -> None:
        busy = self.task is not None or self.has_preview
        self.state["resume"] = {"step": self.state["step"]} if busy else None
        if isinstance(request, ProductAliasRequest):
            started = self._propose_product_alias(request.alias, request.product_words)
        elif isinstance(request, MemoryRequest):
            started = self._forget_request(request.words)
        elif isinstance(request, AliasRequest):
            started = self._alias_request(request)
        else:
            started = self._registration_start(request)
        if not started:
            self.state["resume"] = None
            if busy:
                self._reprompt()

    def _end_side(self, *, quiet: bool = False) -> None:
        self.state["proposal"] = None
        resume = self.state.get("resume")
        self.state["resume"] = None
        if not resume or (self.task is None and not self.has_preview):
            self.state["step"] = "idle"
            return
        self.state["step"] = resume["step"]
        if not quiet:
            self._reprompt()

    def _offer_proposal(self) -> None:
        proposal = self.state["proposal"]
        if proposal["kind"] == "alias":
            self._offer("remember_alias", [proposal["customer_id"]])
        else:
            self._offer("confirm_registration", [])

    def _side_text(self, parsed: Parsed, decision: str | None) -> bool:
        """Handle a message while a proposal is open. False = the proposal was dropped and the
        message should be handled as a normal one."""
        proposal = self.state.get("proposal")
        if proposal is None:
            self._end_side(quiet=True)
            return False
        step = self.state["step"]
        if decision in ("no", "cancel"):
            self._decline_proposal()
            return True
        if decision == "yes" and step != "registering":
            self._accept_proposal()
            return True
        request = parsed.request
        if (
            self._is_new_request(parsed)
            or isinstance(request, (QueryRequest, AliasRequest, ProductAliasRequest, MemoryRequest))
            or (isinstance(request, RegisterRequest) and bool(request.names))
        ):
            # A new request replaces the unconfirmed proposal; nothing was saved from it.
            self.say(self._side_dropped_text(proposal["kind"]))
            self._end_side(quiet=True)
            return False
        if proposal["kind"] in MEMORY_KINDS:
            self.say(self.t.FORGET_REASK if proposal["kind"] == "forget" else self.t.MEMORY_REASK)
            return True
        if proposal["kind"] == "alias":
            self._offer_proposal()
            self.say(self.t.ALIAS_REASK)
            return True
        self._registration_answer(parsed)
        return True

    def _side_dropped_text(self, kind: str) -> str:
        if kind == "alias":
            return self.t.ALIAS_NOT_SAVED
        if kind == "product_alias":
            return self.t.MEMORY_NOT_SAVED
        if kind == "forget":
            return self.t.FORGET_KEPT
        return self.t.REG_CANCELLED

    def _decline_proposal(self) -> None:
        proposal = self.state["proposal"]
        if proposal["kind"] in MEMORY_KINDS:
            self.say(self._side_dropped_text(proposal["kind"]))
        elif proposal["kind"] == "alias":
            self.state["typed_spelling"] = None
            self.say(self.t.ALIAS_NOT_SAVED)
        else:
            self.say(self.t.REG_CANCELLED)
        self._end_side()

    def _accept_proposal(self) -> None:
        kind = self.state["proposal"]["kind"]
        if kind == "product_alias":
            self._save_product_alias()
        elif kind == "forget":
            self._forget_confirmed()
        elif kind == "alias":
            self._save_alias()
        else:
            self._register_confirmed()

    # Aliases ---------------------------------------------------------------------------

    def _note_typed_spelling(self, customer: Customer, typed: dict[str, Any]) -> str | None:
        """After a suggestion tap, remember (in the conversation only) what was typed, so the
        shopkeeper can ask to save it. Returns the spelling for the hint, or None."""
        parts: list[list[str]] = []
        if typed.get("detail") == "first_name" and typed.get("first"):
            parts.append(["first", typed["first"]])
            if typed.get("last"):
                parts.append(["last", typed["last"]])
        elif typed.get("detail") == "last_name" and typed.get("last"):
            parts.append(["last", typed["last"]])
        new = [p for p in parts if not self._is_known_spelling(customer, p[0], p[1])]
        if not new:
            return None
        self.state["typed_spelling"] = {"customer_id": customer.id, "aliases": new}
        return " ".join(text for _, text in new)

    @staticmethod
    def _is_known_spelling(customer: Customer, part: str, text: str) -> bool:
        key = normalize_name_key(text)
        canonical = customer.first_name_key if part == "first" else customer.last_name_key
        return key == canonical or any(a.name_part == part and a.normalized == key for a in customer.aliases)

    def _alias_target(self, names: list[str]) -> Customer | None:
        if names:
            customer = self._lookup(names, None)
        else:
            task_customer = self.task.get("customer_id") if self.task else None
            customer_id = task_customer or self.state.get("last_customer_id")
            customer = get_customer(self.db, self.shop_id, customer_id) if customer_id else None
        if customer is None or not customer.is_active:
            self.say(self.t.ALIAS_WHO)
            return None
        return customer

    def _alias_request(self, request: AliasRequest) -> bool:
        if request.this_spelling and not request.alias:
            typed = self.state.get("typed_spelling")
            if not typed:
                self.say(self.t.NO_SPELLING_TO_REMEMBER)
                return False
            customer = get_customer(self.db, self.shop_id, typed["customer_id"])
            spellings = [(part, text) for part, text in typed["aliases"]]
        else:
            if request.names and self._lookup(request.names, None) is None:
                # Day 2: "remember noodles as Maggi" / "Maggi is also called noodles" with no such
                # customer but a product of that name: the same words teach a product alias.
                started = self._product_alias_from_customer_phrasing(request)
                if started is not None:
                    return started
            target = self._alias_target(request.names)
            if target is None:
                return False
            customer = target
            spellings = [("first", request.alias[0])]
            if len(request.alias) > 1:
                spellings.append(("last", request.alias[1]))
        return self._propose_alias(customer, spellings)

    def _propose_alias(self, customer: Customer, spellings: list[tuple[str, str]]) -> bool:
        kept: list[dict[str, str]] = []
        shared: dict[int, Customer] = {}
        for part, text in spellings:
            try:
                clean = validate_name(text, "alias")
            except DomainError:
                self.say(self.t.ALIAS_INVALID)
                return False
            if self._is_known_spelling(customer, part, clean):
                continue
            kept.append({"name_part": part, "alias": clean})
            if part == "first":
                # Another customer answers to this name too: the alias will not resolve silently.
                for other in customers_named(
                    self.db, self.shop_id, "first", normalize_name_key(clean), exclude_id=customer.id
                ):
                    shared[other.id] = other
        if not kept:
            self.say(self.t.alias_exists(" ".join(text for _, text in spellings), customer.full_name))
            return False
        self.state["proposal"] = {
            "kind": "alias",
            "customer_id": customer.id,
            "aliases": kept,
            "shared_with_ids": list(shared),
        }
        self.state["step"] = "confirming_alias"
        self._offer_proposal()
        spelling = " ".join(a["alias"] for a in kept)
        self.say(self.t.ask_remember_alias(spelling, customer.full_name, customer.code))
        if shared:
            others = ", ".join(f"{c.full_name} ({c.code})" for c in shared.values())
            self.say(self.t.alias_shared(kept[0]["alias"], others))
        return True

    def _save_alias(self) -> None:
        proposal = self.state["proposal"]
        customer = get_customer(self.db, self.shop_id, proposal["customer_id"])
        saved: list[str] = []
        for alias in proposal["aliases"]:
            try:
                add_alias(
                    self.db, self.shop_id, customer.id, alias["name_part"], alias["alias"], self.now, commit=False
                )
            except DomainError:
                continue  # saved meanwhile (or now the canonical name): nothing to add
            saved.append(alias["alias"])
        self.state["typed_spelling"] = None
        self.state["last_customer_id"] = customer.id
        if saved:
            self.say(self.t.alias_saved(" ".join(saved), customer.full_name))
        else:
            spelling = " ".join(a["alias"] for a in proposal["aliases"])
            self.say(self.t.alias_exists(spelling, customer.full_name))
        self._end_side()

    # Day 2: Shop-specific Memory -----------------------------------------------------------
    # Product aliases are learned and aliases forgotten only after an explicit yes, inside this
    # turn's transaction (commit=False), audited by the products / customers services. The API
    # endpoints for aliases are unchanged; the guards below are chat-only.

    def _product_alias_from_customer_phrasing(self, request: AliasRequest) -> bool | None:
        """None = no product is named either way: the Round 2 customer reading stays."""
        alias = " ".join(request.alias)
        named = products.resolve(self.db, self.shop_id, request.names)
        other = products.resolve(self.db, self.shop_id, request.alias)
        if named.status == "not_found" and other.status == "not_found":
            return None
        return self._propose_product_alias(alias, request.names)

    def _whole_match(self, words: list[str]) -> products.ProductMatch | None:
        """The products named by exactly these words (not a part of them), or None."""
        match = products.resolve(self.db, self.shop_id, words)
        if match.status != "not_found" and product_key(match.query) == product_key(" ".join(words)):
            return match
        return None

    def _propose_product_alias(self, alias: str, product_words: list[str]) -> bool:
        t = self.t
        match = products.resolve(self.db, self.shop_id, product_words)
        if match.status == "not_found":
            # "Maggi means noodles": only the other side names a product, so read it that way round.
            swapped = self._whole_match(alias.split())
            if swapped is not None:
                alias, match = " ".join(product_words), swapped
        if match.status == "not_found":
            self.say(t.memory_product_not_found(match.query, [p.name for p in match.suggestions]))
            return False
        if match.status == "ambiguous":
            names = ", ".join(f"{p.name} ({p.code})" for p in match.products)
            self.say(t.memory_product_ambiguous(match.query, names))
            return False
        product = match.products[0]
        try:
            alias = validate_product_name(alias, "alias")
        except DomainError:
            self.say(t.MEMORY_ALIAS_INVALID)
            return False
        if is_command_alias(alias):
            self.say(t.memory_alias_command(alias))
            return False
        key = product_key(alias)
        if key == product.name_key or any(a.normalized == key for a in product.aliases):
            self.say(t.memory_alias_exists(alias, product.name))
            return False
        conflict = self._alias_conflict(product, alias)
        if conflict is not None:
            self.say(conflict)
            return False
        self.state["proposal"] = {"kind": "product_alias", "product_id": product.id, "alias": alias}
        self.state["step"] = "confirming_memory"
        self.say(t.ask_memory_alias(alias, product.name, product.code))
        return True

    def _alias_conflict(self, product: Product, alias: str) -> str | None:
        """The chat's refusal for a conflicting alias (products.alias_conflict, the same rule the
        alias API enforces), or None. Checked again when the yes arrives."""
        conflict = products.alias_conflict(self.db, self.shop_id, product.id, alias)
        if conflict is None:
            return None
        if conflict.other is None:
            return self.t.memory_alias_command(alias)
        if conflict.code == "ALIAS_IS_PRODUCT_NAME":
            return self.t.memory_alias_is_product(alias, conflict.other.name)
        return self.t.memory_alias_taken(alias, conflict.other.name)

    def _save_product_alias(self) -> None:
        proposal = self.state["proposal"]
        try:
            product = products.get_product(self.db, self.shop_id, proposal["product_id"])
        except NotFoundError:
            product = None
        conflict = None if product is None else self._alias_conflict(product, proposal["alias"])
        if product is None or not product.is_active:
            self.say(self.t.MEMORY_PRODUCT_GONE)
        elif conflict is not None:  # another product took this name since the proposal
            self.say(conflict)
        else:
            try:
                products.add_alias(self.db, self.shop_id, product.id, proposal["alias"], self.now, commit=False)
            except DomainError:  # saved meanwhile: nothing to add
                self.say(self.t.memory_alias_exists(proposal["alias"], product.name))
            else:
                self.say(self.t.memory_alias_saved(proposal["alias"], product.name))
        self._end_side()

    def _forget_request(self, words: list[str]) -> bool:
        text = " ".join(words)
        product_rows = self.db.execute(
            select(ProductAlias, Product)
            .join(Product, Product.id == ProductAlias.product_id)
            .where(ProductAlias.shop_id == self.shop_id, Product.shop_id == self.shop_id,
                   ProductAlias.normalized == product_key(text))
            .order_by(ProductAlias.id)
        ).all()
        customer_rows = self.db.execute(
            select(CustomerAlias, Customer)
            .join(Customer, Customer.id == CustomerAlias.customer_id)
            .where(CustomerAlias.shop_id == self.shop_id, Customer.shop_id == self.shop_id,
                   CustomerAlias.normalized == normalize_name_key(text))
            .order_by(CustomerAlias.id)
        ).all()
        if not product_rows and not customer_rows:
            self.say(self.t.forget_none(text))
            return False
        owners = [f"{p.name} ({p.code})" for _, p in product_rows]
        owners += [f"{c.full_name} ({c.code})" for _, c in customer_rows]
        self.state["proposal"] = {
            "kind": "forget",
            "alias": text,
            "product_aliases": [[a.id, p.id] for a, p in product_rows],
            "customer_aliases": [[a.id, c.id] for a, c in customer_rows],
        }
        self.state["step"] = "confirming_memory"
        self.say(self.t.ask_forget(text, ", ".join(owners)))
        return True

    def _forget_confirmed(self) -> None:
        proposal = self.state["proposal"]
        removed = 0
        for alias_id, product_id in proposal["product_aliases"]:
            try:
                products.delete_alias(self.db, self.shop_id, product_id, alias_id, self.now, commit=False)
                removed += 1
            except NotFoundError:
                continue  # removed meanwhile
        for alias_id, customer_id in proposal["customer_aliases"]:
            try:
                delete_customer_alias(self.db, self.shop_id, customer_id, alias_id, self.now, commit=False)
                removed += 1
            except NotFoundError:
                continue
        self.say(self.t.forgot(proposal["alias"]) if removed else self.t.forget_none(proposal["alias"]))
        self._end_side()

    def _memory_list(self) -> None:
        found = memory.list_memory(self.db, self.shop_id)
        shown_products = found["products"][:MEMORY_LIST_LIMIT]
        shown_customers = found["customers"][:MEMORY_LIST_LIMIT]
        # No `result`: the frozen frontend draws any result type it does not know as the daily
        # summary card (and fails on it). The list is in the reply text; GET /api/memory has the data.
        if not found["products"] and not found["customers"]:
            self.say(self.t.MEMORY_NONE)
            return
        t = self.t
        lines = [t.memory_header(len(found["products"]), len(found["customers"]))]
        lines += [t.memory_product_line(m["alias"], m["product"]["name"], m["product"]["code"]) for m in shown_products]
        if len(found["products"]) > MEMORY_LIST_LIMIT:
            lines.append(t.memory_more(len(found["products"]) - MEMORY_LIST_LIMIT))
        lines += [
            t.memory_customer_line(m["alias"], m["customer"]["full_name"], m["customer"]["code"])
            for m in shown_customers
        ]
        if len(found["customers"]) > MEMORY_LIST_LIMIT:
            lines.append(t.memory_more(len(found["customers"]) - MEMORY_LIST_LIMIT))
        self.say("\n".join(lines))

    # Registration --------------------------------------------------------------------------

    def _registration_start(self, request: RegisterRequest) -> bool:
        names = request.names
        self.state["proposal"] = {
            "kind": "registration",
            "first": names[0] if names else None,
            "last": names[1] if len(names) > 1 else None,
            "mobile": request.mobile,
            "awaiting": None,
        }
        self._registration_next()
        return True

    def _reg_ask(self, awaiting: str, message: str) -> None:
        self.state["step"] = "registering"
        self.state["proposal"]["awaiting"] = awaiting
        if message:
            self.say(message)

    def _registration_next(self) -> None:
        """Validate what is known, ask for what is missing, then show the proposal."""
        p = self.state["proposal"]
        if not p["first"]:
            self._reg_ask("name", self.t.REG_ASK_NAME)
            return
        if not p["last"]:
            self._reg_ask("surname", self.t.reg_ask_surname(p["first"]))
            return
        if p["mobile"]:
            try:
                p["mobile"] = normalize_mobile(p["mobile"])
            except DomainError as exc:
                p["mobile"] = None
                self.say(r.error(self.language, exc.code, exc.details))
                self._reg_ask("mobile", self.t.REG_ASK_MOBILE)
                return

        # Canonical names are Latin script; a Telugu/Hindi name gets a proposal the shopkeeper
        # confirms with this same yes, and the original spelling becomes a verified alias.
        names = transliteration_proposals(p["first"], p["last"])
        try:
            first = validate_canonical_name(names.first_name.proposal, "first_name")
            last = validate_canonical_name(names.last_name.proposal, "last_name")
        except DomainError as exc:
            p["first"] = p["last"] = None
            self.say(r.error(self.language, exc.code, exc.details))
            self._reg_ask("name", self.t.REG_ASK_NAME)
            return
        p.update(
            canonical_first=first,
            canonical_last=last,
            native_first=p["first"] if names.first_name.needs_confirmation else None,
            native_last=p["last"] if names.last_name.needs_confirmation else None,
        )

        # Search existing customers first: by the English name and by the spelling as said.
        existing: dict[int, Customer] = {
            c.id: c
            for c in same_full_name_customers(
                self.db, self.shop_id, normalize_name_key(first), normalize_name_key(last)
            )
        }
        try:
            found = identify_customer(
                self.db, self.shop_id, _identify_request(first_name=p["first"], last_name=p["last"])
            )
        except DomainError:
            found = None
        if found is not None and found.status == "matched" and found.customer is not None:
            existing[found.customer.id] = found.customer
        elif found is not None and found.status == "needs_mobile":
            existing.update({c.id: c for c in found.candidates})
        p["existing_ids"] = list(existing)

        if p["mobile"]:
            owner = customer_with_mobile(self.db, self.shop_id, p["mobile"])
            if owner is not None:
                p["mobile"] = None
                self.say(self.t.reg_mobile_taken(owner.code, owner.full_name))
                self._reg_ask("mobile", "")
                return
        elif existing:
            listed = "; ".join(f"{c.full_name} ({c.code}, {c.mobile or '-'})" for c in existing.values())
            self.say(self.t.reg_exists(f"{first} {last}", listed))
            self._reg_ask("mobile", "")
            return

        p["awaiting"] = None
        self.state["step"] = "confirming_registration"
        self._offer_proposal()
        native = None
        if p["native_first"] or p["native_last"]:
            native = f"{p['first']} {p['last']}"
        self.say(self.t.reg_confirm(first, last, p["mobile"], native))

    def _registration_answer(self, parsed: Parsed) -> None:
        """An answer or a correction before the registration is confirmed."""
        p = self.state["proposal"]
        changed = False
        if parsed.phone:
            p["mobile"] = parsed.phone
            changed = True
        surname_at = next((i for i, t in enumerate(parsed.tokens) if t.text in lx.SURNAME_WORDS), None)
        awaiting = p.get("awaiting")
        if surname_at is not None:
            # "The surname is Customer": the name reader skips app words like "customer", so a
            # short, plain answer is also read as the surname (never one with an amount,
            # payment, question or yes / no: see surname_answer).
            names = name_run(parsed.raw, parsed.tokens, surname_at + 1) or surname_answer(parsed, surname_at + 1)
            if names:
                p["last"] = " ".join(names)
                changed = True
        elif not changed:
            names = name_run(parsed.raw, parsed.tokens)
            if not names and awaiting == "surname":
                names = surname_answer(parsed)  # "Customer", as the answer to the surname question
            if names and awaiting == "surname":
                p["last"] = " ".join(names)
                changed = True
            elif names and (awaiting == "name" or len(names) == 2):
                p["first"] = names[0]
                p["last"] = names[1] if len(names) > 1 else None
                changed = True
            elif awaiting == "mobile" and not parsed.words and re.search(r"\d", parsed.raw):
                p["mobile"] = re.sub(r"\D", "", parsed.raw)  # validated in _registration_next
                changed = True
        if not changed:
            if self.state["step"] == "confirming_registration":
                self._offer_proposal()
                self.say(self.t.REG_REASK)
            else:
                self.say(self.t.DIDNT_UNDERSTAND)
                self._registration_next()
            return
        self._registration_next()

    def _register_confirmed(self) -> None:
        p = self.state["proposal"]
        natives = bool(p.get("native_first") or p.get("native_last"))
        data = CustomerCreate(
            first_name=p["canonical_first"],
            last_name=p["canonical_last"],
            mobile=p["mobile"],
            native_first_name=p.get("native_first"),
            native_last_name=p.get("native_last"),
            transliteration_confirmed=natives,
        )
        try:
            customer, _ = register_customer(self.db, self.shop_id, data, self.now, commit=False)
        except DomainError as exc:
            # Checked again under this turn's lock: say why, and ask again.
            self.say(r.error(self.language, exc.code, exc.details))
            if exc.code in ("MOBILE_ALREADY_REGISTERED", "MOBILE_REQUIRED_FOR_DUPLICATE_NAME", "INVALID_MOBILE"):
                p["mobile"] = None
            self._registration_next()
            return
        self.state["last_customer_id"] = customer.id
        self.say(self.t.reg_saved(customer.full_name, customer.code))
        # A sale or payment that was waiting to identify its customer continues with this one.
        task = self.task
        attach = (
            task is not None
            and task.get("customer_id") is None
            and not task.get("walk_in")
            and task.get("awaiting") in ("customer", "surname", "mobile")
        )
        self._end_side(quiet=attach)
        if attach and task is not None:
            task.update(
                customer_id=customer.id,
                first_name=customer.first_name,
                last_name=customer.last_name,
                mobile=customer.mobile,
                identity_confirmed=False,
                awaiting=None,
            )
            self.say(self.t.using_new_customer(customer.full_name))
            self._advance()
