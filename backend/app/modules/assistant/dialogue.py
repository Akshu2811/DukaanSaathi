"""The conversation state machine for one turn: sales and customer payments, in English,
Hindi and Telugu (milestones 2A and 2B; cash and udhaar only).

Steps: idle → collecting (customer / amount questions) → identifying (surname, mobile, pick)
→ verifying (namesake) → awaiting_confirmation → idle.

A Turn works on a COPY of the stored state, inside the caller's single locked database
transaction. The caller writes the new state with a conditional UPDATE on state_version.
It never writes ledger rows itself: previews use ledger.plan_sale / plan_repayment, and only
pending.confirm (after an explicit yes or Confirm tap) calls the ledger's record functions.
"""

import copy
import re
from dataclasses import dataclass, field
from datetime import datetime
from types import ModuleType
from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import ConflictError, DomainError
from app.modules.assistant import pending
from app.modules.assistant import replies as r
from app.modules.assistant.nlu import lexicon as lx
from app.modules.assistant.nlu.confirm import classify
from app.modules.assistant.nlu.grounding import (
    Evidence,
    SaleAmounts,
    answer_for,
    answer_repayment,
    ground_repayment,
    ground_sale,
    resolve,
    resolve_repayment,
)
from app.modules.assistant.nlu.rules import Parsed, capitalize, extract_name
from app.modules.customers.schemas import CustomerBrief, IdentifyRequest
from app.modules.customers.service import full_name_duplicate_ids, get_customer, identify_customer
from app.modules.ledger import service as ledger
from app.modules.ledger.models import LedgerTransaction

MAX_RETRIES = 2
_WALK_IN_WORDS = frozenset({"walk", "walkin", "counter", "nobody", "none", "కౌంటర్", "काउंटर", "बिना"})
SELECTION_TYPES = ("candidate", "suggestion", "verify_namesake")


def initial_state() -> dict[str, Any]:
    return {"step": "idle", "task": None, "offer": None, "pending_action_id": None}


@dataclass
class Selection:
    offer_id: str
    type: str
    customer_id: int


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
    # Actions whose confirmation was rejected by the ledger in an earlier attempt of this turn.
    failures: dict[int, DomainError] = field(default_factory=dict)
    messages: list[str] = field(default_factory=list)
    transaction: LedgerTransaction | None = None
    balance_paise: int | None = None
    replayed: bool = False
    # Raised by the service AFTER commit (the turn's changes are kept).
    after_commit_error: DomainError | None = None

    def __post_init__(self) -> None:
        state = copy.deepcopy(self.state) if self.state else initial_state()
        if "sale" in state and "task" not in state:  # stored by milestone 2A
            task = state.pop("sale")
            if task is not None:
                task.setdefault("kind", "sale")
            state["task"] = task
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

    def _reset(self) -> None:
        self.state.update(step="idle", task=None, offer=None, pending_action_id=None)

    def _offer(self, kind: str, customer_ids: list[int]) -> None:
        self.state["offer"] = {
            "offer_id": f"{self.conversation_id}-{self.next_version}",
            "type": kind,
            "customer_ids": customer_ids,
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

        if decision == "cancel" or (decision == "no" and step != "idle"):
            self._cancel_everything()
            return
        if step == "awaiting_confirmation" and decision == "yes":
            self._confirm(self.state["pending_action_id"])
            return
        if step == "awaiting_confirmation":
            if self._is_new_request(parsed):
                self._supersede_pending()
                self._start(parsed)
            else:
                self.say(self.t.CONFIRM_REASK_PAYMENT if self.is_payment else self.t.CONFIRM_REASK)
            return
        if self.task is not None and step != "idle":
            if self._is_new_request(parsed):
                self._start(parsed)
            else:
                self._answer(parsed)
            return
        self._route(parsed)

    def on_selection(self, selection: Selection) -> None:
        offer = self.state.get("offer")
        self.state["offer"] = None
        if not offer or offer["offer_id"] != selection.offer_id or self.task is None:
            raise ConflictError(
                "SELECTION_STALE", "These choices are out of date. Please look at the latest message."
            )
        if offer["type"] != selection.type or selection.customer_id not in offer["customer_ids"]:
            raise DomainError(
                "SELECTION_NOT_OFFERED",
                "That customer was not one of the choices offered.",
                details={"customer_id": selection.customer_id},
            )
        customer = get_customer(self.db, self.shop_id, selection.customer_id)
        if not customer.is_active:
            raise DomainError("CUSTOMER_INACTIVE", "That customer is inactive.")
        task = self.task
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
        else:  # verify_namesake
            if task.get("customer_id") != customer.id:
                raise DomainError("SELECTION_NOT_OFFERED", "That customer was not the one to verify.")
            task["identity_confirmed"] = True
        self._advance()

    def on_confirm_button(self, action_id: int) -> None:
        self.state["offer"] = None
        self._confirm(action_id, from_button=True)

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
        elif parsed.intent == "query":
            self.say(self.t.QUERY_NOT_YET)
        else:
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
        had_work = self.task is not None or action_id is not None
        if action_id is not None:
            pending.cancel(self.db, action_id, self.now)
        self._reset()
        self.say(self.t.CANCELLED if had_work else self.t.NOTHING_TO_CANCEL)

    def _supersede_pending(self) -> None:
        if pending.supersede_live(self.db, conversation_id=self.conversation_id, now=self.now):
            self.say(self.t.SUPERSEDED)
        self.state["pending_action_id"] = None

    # --- task flow ------------------------------------------------------------------------

    def _start(self, parsed: Parsed) -> None:
        kind = "repayment" if parsed.intent == "repayment" else "sale"
        if kind == "sale":
            amounts = ground_sale(parsed, walk_in=parsed.walk_in)
        else:
            amounts = ground_repayment(parsed)
        self.state["task"] = {
            "kind": kind,
            "first_name": parsed.first_name,
            "last_name": parsed.last_name,
            "mobile": None,
            "walk_in": parsed.walk_in and kind == "sale",
            "customer_id": None,
            "identity_confirmed": False,
            "awaiting": None,
            "retries": 0,
            "amounts": amounts.to_dict(),
        }
        if amounts.upi:
            self.say(self.t.UPI_NOT_SUPPORTED_PAYMENT if kind == "repayment" else self.t.UPI_NOT_SUPPORTED)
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
        awaiting = task.get("awaiting")
        words = set(parsed.words)

        if awaiting == "customer":
            if words & _WALK_IN_WORDS or parsed.walk_in:
                if self.is_payment:
                    self.say(self.t.PAYMENT_NEEDS_CUSTOMER)
                    self._retry()
                    return
                task["walk_in"] = True
                amounts = self._amounts()
                if "total" in amounts.fields and "cash" not in amounts.fields and len(amounts.mentioned) <= 1:
                    amounts.fields["cash"] = Evidence(amounts.fields["total"].paise, "structural", "walk-in sale")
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
        elif awaiting in ("total", "cash", "repayment"):
            amounts = self._amounts()
            evidence = (
                answer_repayment(parsed) if awaiting == "repayment" else answer_for(awaiting, parsed, amounts)
            )
            if evidence is None:
                if parsed.upi:
                    self.say(self.t.UPI_NOT_SUPPORTED_PAYMENT if self.is_payment else self.t.UPI_NOT_SUPPORTED)
                self._retry()
                return
            amounts.fields[awaiting] = evidence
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
        if not task.get("first_name"):
            self._ask("collecting", "customer", self.t.ASK_PAYER if self.is_payment else self.t.ASK_CUSTOMER)
            return False
        try:
            found = identify_customer(
                self.db,
                self.shop_id,
                IdentifyRequest(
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
            self._offer("suggestion", [c.id for c in found.suggestions])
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

        # 1. Who is the customer? (never guessed; see customers.service.identify_customer)
        if not task["walk_in"] and task["customer_id"] is None and not self._identify():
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
            else:
                text = self.t.ASK_CASH
            self._ask("collecting", resolution.ask, text)
            return

        f = resolution.fields
        payload = {
            "customer_id": task["customer_id"],
            "total_paise": f["total"].paise,
            "cash_paise": f["cash"].paise,
            "credit_paise": f["credit"].paise if f["credit"].source != "derived" else None,
            "note": None,
            "identity_confirmed": bool(task["identity_confirmed"]),
        }
        try:
            plan = ledger.plan_sale(
                self.db,
                self.shop_id,
                customer_id=payload["customer_id"],
                total_paise=payload["total_paise"],
                cash_paise=payload["cash_paise"],
                credit_paise=payload["credit_paise"],
                note=None,
                identity_confirmed=payload["identity_confirmed"],
            )
        except DomainError as exc:
            self.say(r.error(self.language, exc.code, exc.details))
            self._reset()
            return
        preview = {
            "customer": CustomerBrief.model_validate(plan.customer).model_dump() if plan.customer else None,
            "total_paise": plan.total_paise,
            "cash_paise": plan.cash_paise,
            "credit_paise": plan.credit_paise,
            "balance_before_paise": plan.balance_before_paise,
            "balance_after_paise": plan.balance_after_paise,
        }
        self._hold("sale", payload, preview, {k: v.to_dict() for k, v in f.items()})

    def _advance_repayment(self, amounts: SaleAmounts) -> None:
        task = self.task
        assert task is not None
        resolution = resolve_repayment(amounts)
        if resolution.problem:
            self.say(r.error(self.language, resolution.problem, resolution.detail))
            self._reset()
            return
        if resolution.ask:
            text = self.t.ASK_REPAYMENT_UNCLEAR if amounts.unclear else self.t.ASK_REPAYMENT
            self._ask("collecting", "repayment", text)
            return

        payment = resolution.fields["repayment"]
        payload = {
            "customer_id": task["customer_id"],
            "amount_paise": payment.paise,
            "note": None,
            "identity_confirmed": bool(task["identity_confirmed"]),
        }
        try:
            plan = ledger.plan_repayment(
                self.db,
                self.shop_id,
                customer_id=payload["customer_id"],
                amount_paise=payload["amount_paise"],
                note=None,
                identity_confirmed=payload["identity_confirmed"],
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
        preview = {
            "customer": CustomerBrief.model_validate(plan.customer).model_dump(),
            "amount_paise": plan.amount_paise,
            "method": "cash",
            "balance_before_paise": plan.balance_before_paise,
            "balance_after_paise": plan.balance_after_paise,
        }
        self._hold("repayment", payload, preview, {"repayment": payment.to_dict()})

    def _hold(self, kind: str, payload: dict[str, Any], preview: dict[str, Any], evidence: dict[str, Any]) -> None:
        task = self.task
        assert task is not None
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
                self.say(self.t.saved_payment(r.rupees, customer.full_name, outcome.balance_paise))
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
