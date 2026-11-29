"""The conversation state machine for one turn (milestone 2A: English sales, cash and credit).

Steps: idle → collecting (customer / amount questions) → identifying (surname, mobile, pick)
→ verifying (namesake) → awaiting_confirmation → idle.

A Turn works on a COPY of the stored state, inside the caller's single locked database
transaction. The caller writes the new state with a conditional UPDATE on state_version.
It never writes ledger rows itself: previews use ledger.plan_sale, and only pending.confirm
(after an explicit yes or Confirm tap) calls the ledger's record function.
"""

import copy
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import ConflictError, DomainError
from app.modules.assistant import pending
from app.modules.assistant import replies as r
from app.modules.assistant.locales import en
from app.modules.assistant.nlu.confirm import classify
from app.modules.assistant.nlu.grounding import Evidence, SaleAmounts, answer_for, ground_sale, resolve
from app.modules.assistant.nlu.rules import Parsed, capitalize, extract_name
from app.modules.customers.schemas import CustomerBrief, IdentifyRequest
from app.modules.customers.service import full_name_duplicate_ids, get_customer, identify_customer
from app.modules.ledger import service as ledger
from app.modules.ledger.models import LedgerTransaction

MAX_RETRIES = 2
_WALK_IN_WORDS = frozenset({"walk", "walkin", "counter", "nobody", "none"})


def initial_state() -> dict[str, Any]:
    return {"step": "idle", "sale": None, "offer": None, "pending_action_id": None}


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
    # Actions whose confirmation was rejected by the ledger in an earlier attempt of this turn.
    failures: dict[int, DomainError] = field(default_factory=dict)
    messages: list[str] = field(default_factory=list)
    transaction: LedgerTransaction | None = None
    balance_paise: int | None = None
    replayed: bool = False
    # Raised by the service AFTER commit (the turn's changes are kept).
    after_commit_error: DomainError | None = None

    def __post_init__(self) -> None:
        self.state = copy.deepcopy(self.state) if self.state else initial_state()

    # --- helpers -------------------------------------------------------------------------

    def say(self, text: str) -> None:
        self.messages.append(text)

    @property
    def sale(self) -> dict[str, Any] | None:
        return self.state.get("sale")

    def _reset(self) -> None:
        self.state.update(step="idle", sale=None, offer=None, pending_action_id=None)

    def _offer(self, kind: str, customer_ids: list[int]) -> None:
        self.state["offer"] = {
            "offer_id": f"{self.conversation_id}-{self.next_version}",
            "type": kind,
            "customer_ids": customer_ids,
        }

    def _amounts(self) -> SaleAmounts:
        assert self.sale is not None
        return SaleAmounts.from_dict(self.sale["amounts"])

    def _store_amounts(self, amounts: SaleAmounts) -> None:
        assert self.sale is not None
        self.sale["amounts"] = amounts.to_dict()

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
        if parsed.script not in ("latin", "other"):
            self.say(en.ONLY_ENGLISH)
            return

        if step == "awaiting_confirmation":
            if self._is_new_sale(parsed):
                self._supersede_pending()
                self._start_sale(parsed)
            else:
                self.say(en.CONFIRM_REASK)
            return
        if self.sale is not None and step != "idle":
            if self._is_new_sale(parsed):
                self._start_sale(parsed)
            else:
                self._answer(parsed)
            return
        self._route(parsed)

    def on_selection(self, selection: Selection) -> None:
        offer = self.state.get("offer")
        self.state["offer"] = None
        if not offer or offer["offer_id"] != selection.offer_id or self.sale is None:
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
        sale = self.sale
        if selection.type == "candidate":
            sale.update(
                customer_id=customer.id,
                first_name=customer.first_name,
                last_name=customer.last_name,
                identity_confirmed=False,
                awaiting=None,
            )
        else:  # verify_namesake
            if sale.get("customer_id") != customer.id:
                raise DomainError("SELECTION_NOT_OFFERED", "That customer was not the one to verify.")
            sale["identity_confirmed"] = True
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
                "This sale was already saved. Use Reverse on the ledger or history screen to correct it.",
            )
        if not pending.cancel(self.db, action_id, self.now):
            raise pending.not_pending_error(action)
        if self.state.get("pending_action_id") == action_id:
            self._reset()
        self.say(en.CANCELLED)

    # --- routing -------------------------------------------------------------------------

    def _route(self, parsed: Parsed) -> None:
        if parsed.intent == "sale":
            self._start_sale(parsed)
        elif parsed.intent == "repayment":
            self.say(en.REPAYMENT_NOT_YET)
        elif parsed.intent == "query":
            self.say(en.QUERY_NOT_YET)
        else:
            self.say(en.HELP)

    @staticmethod
    def _is_new_sale(parsed: Parsed) -> bool:
        """A complete new request (a name or walk-in, plus sale words or amounts), not an answer."""
        return parsed.intent == "sale" and (parsed.first_name is not None or parsed.walk_in) and (
            bool(parsed.money) or bool(set(parsed.words) & {"bought", "took", "sale", "sold", "purchased"})
        )

    def _cancel_everything(self) -> None:
        action_id = self.state.get("pending_action_id")
        had_work = self.sale is not None or action_id is not None
        if action_id is not None:
            pending.cancel(self.db, action_id, self.now)
        self._reset()
        self.say(en.CANCELLED if had_work else en.NOTHING_TO_CANCEL)

    def _supersede_pending(self) -> None:
        if pending.supersede_live(self.db, conversation_id=self.conversation_id, now=self.now):
            self.say(en.SUPERSEDED)
        self.state["pending_action_id"] = None

    # --- sale flow -------------------------------------------------------------------------

    def _start_sale(self, parsed: Parsed) -> None:
        amounts = ground_sale(parsed, walk_in=parsed.walk_in)
        self.state["sale"] = {
            "first_name": parsed.first_name,
            "last_name": parsed.last_name,
            "mobile": None,
            "walk_in": parsed.walk_in,
            "customer_id": None,
            "identity_confirmed": False,
            "awaiting": None,
            "retries": 0,
            "amounts": amounts.to_dict(),
        }
        if amounts.upi:
            self.say(en.UPI_NOT_SUPPORTED)
        self._advance()

    def _retry(self) -> None:
        assert self.sale is not None
        self.sale["retries"] = self.sale.get("retries", 0) + 1
        if self.sale["retries"] > MAX_RETRIES:
            self._reset()
            self.say(en.START_OVER)
        else:
            self.say(en.DIDNT_UNDERSTAND)
            self._advance()

    def _answer(self, parsed: Parsed) -> None:
        sale = self.sale
        assert sale is not None
        awaiting = sale.get("awaiting")
        words = set(parsed.words)

        if awaiting == "customer":
            if words & _WALK_IN_WORDS or parsed.walk_in:
                sale["walk_in"] = True
                amounts = self._amounts()
                if "total" in amounts.fields and "cash" not in amounts.fields and len(amounts.mentioned) <= 1:
                    amounts.fields["cash"] = Evidence(amounts.fields["total"].paise, "structural", "walk-in sale")
                    self._store_amounts(amounts)
            else:
                names = extract_name(parsed.tokens)
                if not names:
                    self._retry()
                    return
                sale["first_name"] = capitalize(names[0])
                sale["last_name"] = capitalize(names[1]) if len(names) > 1 else None
        elif awaiting == "surname":
            names = [t.text for t in parsed.tokens if t.is_word]
            if not names:
                self._retry()
                return
            sale["last_name"] = capitalize(" ".join(names[:2]))
        elif awaiting == "mobile":
            digits = re.sub(r"\D", "", parsed.raw)
            if len(digits) < 10:
                self._retry()
                return
            sale["mobile"] = digits
        elif awaiting in ("total", "cash"):
            amounts = self._amounts()
            evidence = answer_for(awaiting, parsed, amounts)
            if evidence is None:
                if parsed.upi:
                    self.say(en.UPI_NOT_SUPPORTED)
                self._retry()
                return
            amounts.fields[awaiting] = evidence
            self._store_amounts(amounts)
        else:
            self._route(parsed)
            return
        sale["awaiting"] = None
        self._advance()

    def _advance(self) -> None:
        sale = self.sale
        assert sale is not None

        # 1. Who is the customer? (never guessed; see customers.service.identify_customer)
        if not sale["walk_in"] and sale["customer_id"] is None:
            if not sale.get("first_name"):
                self._ask("collecting", "customer", en.ASK_CUSTOMER)
                return
            try:
                found = identify_customer(
                    self.db,
                    self.shop_id,
                    IdentifyRequest(
                        first_name=sale["first_name"],
                        last_name=sale.get("last_name"),
                        mobile=sale.get("mobile"),
                    ),
                )
            except DomainError as exc:
                sale["mobile"] = None
                self.say(r.error(exc.code, exc.details))
                self._ask("identifying", "mobile", "")
                return
            if found.status == "matched" and found.customer is not None:
                sale["customer_id"] = found.customer.id
                sale["first_name"], sale["last_name"] = found.customer.first_name, found.customer.last_name
            elif found.status == "needs_surname":
                self._offer("candidate", [c.id for c in found.candidates])
                self._ask("identifying", "surname", en.ask_surname(sale["first_name"], len(found.candidates)))
                return
            elif found.status == "needs_mobile":
                full = f"{sale['first_name']} {sale['last_name']}"
                self._offer("candidate", [c.id for c in found.candidates])
                message = en.pick_from_list(full) if found.requires_explicit_selection else en.ask_mobile(full)
                self._ask("identifying", "mobile", message)
                return
            else:
                detail = found.not_found_at or "first_name"
                self.say(en.not_found(detail, sale["first_name"], sale.get("last_name")))
                if detail == "first_name":
                    sale.update(first_name=None, last_name=None, mobile=None)
                    self._ask("identifying", "customer", "")
                elif detail == "last_name":
                    sale["last_name"] = None
                    self._ask("identifying", "surname", "")
                else:
                    sale["mobile"] = None
                    self._ask("identifying", "mobile", "")
                return

        # 2. Namesakes must be verified explicitly before anything else.
        if sale["customer_id"] is not None and not sale["identity_confirmed"]:
            customer = get_customer(self.db, self.shop_id, sale["customer_id"])
            if full_name_duplicate_ids(self.db, self.shop_id, customer):
                self._offer("verify_namesake", [customer.id])
                self.state["step"] = "verifying"
                sale["awaiting"] = None
                self.say(en.verify_namesake(customer.full_name, customer.code, customer.mobile))
                return

        # 3. Amounts: every field grounded, or one question.
        amounts = self._amounts()
        resolution = resolve(amounts)
        if resolution.problem:
            self.say(r.error(resolution.problem, resolution.detail))
            self._reset()
            return
        if resolution.ask:
            if resolution.ask == "total":
                text = en.ASK_TOTAL_UNCLEAR if amounts.unclear and not amounts.fields else en.ASK_TOTAL
            else:
                text = en.ASK_CASH
            self._ask("collecting", resolution.ask, text)
            return

        # 4. Validate with the ledger (saves nothing), then hold it for confirmation.
        f = resolution.fields
        payload = {
            "customer_id": sale["customer_id"],
            "total_paise": f["total"].paise,
            "cash_paise": f["cash"].paise,
            "credit_paise": f["credit"].paise if f["credit"].source != "derived" else None,
            "note": None,
            "identity_confirmed": bool(sale["identity_confirmed"]),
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
            self.say(r.error(exc.code, exc.details))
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
        evidence = {k: v.to_dict() for k, v in f.items()}
        action = pending.create(
            self.db,
            shop_id=self.shop_id,
            conversation_id=self.conversation_id,
            kind="sale",
            payload=payload,
            preview=preview,
            evidence=evidence,
            now=self.now,
            ttl_seconds=self.ttl_seconds,
        )
        self.state["pending_action_id"] = action.id
        self.state["step"] = "awaiting_confirmation"
        sale["awaiting"] = None
        self.say(r.preview(preview, evidence))

    def _ask(self, step: str, awaiting: str, message: str) -> None:
        assert self.sale is not None
        self.state["step"] = step
        self.sale["awaiting"] = awaiting
        if message:
            self.say(message)

    # --- confirmation ----------------------------------------------------------------------

    def _confirm(self, action_id: int | None, *, from_button: bool = False) -> None:
        if action_id is None:
            self.say(en.NOTHING_TO_CONFIRM)
            return
        if action_id in self.failures:
            # The ledger rejected it in the previous attempt (rolled back); record the failure.
            error = self.failures[action_id]
            pending.mark_failed(self.db, action_id, error.code, self.now)
            if self.state.get("pending_action_id") == action_id:
                self._reset()
            self.say(r.error(error.code, error.details))
            return

        outcome = pending.confirm(self.db, self.shop_id, action_id, self.now)
        if outcome.status == "saved":
            self._reset()
            self.transaction = outcome.transaction
            self.balance_paise = outcome.balance_paise
            customer = outcome.transaction.customer if outcome.transaction else None
            self.say(en.saved(r.rupees, customer.full_name if customer else None, outcome.balance_paise))
        elif outcome.status == "replayed":
            self.transaction = outcome.transaction
            self.balance_paise = outcome.balance_paise
            self.replayed = True
            if self.state.get("pending_action_id") == action_id:
                self._reset()
            self.say(en.ALREADY_SAVED)
        elif outcome.status == "expired":
            if self.state.get("pending_action_id") == action_id:
                self._reset()
            self.say(en.EXPIRED)
            if from_button:
                self.after_commit_error = ConflictError(
                    "ACTION_EXPIRED", "This preview expired. Nothing was saved."
                )
        else:  # cancelled / superseded / failed
            if from_button:
                raise pending.not_pending_error(outcome.action)
            self.say(en.NOTHING_TO_CONFIRM)
