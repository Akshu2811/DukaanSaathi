"""Turns the amounts in a message into sale fields, each with evidence, or a question.

Sale fields: total, cash, upi, credit (udhaar), with cash + UPI + credit = total. Every field
carries where it came from:
- explicit:   a cue word next to the amount ("for 500", "200 cash", "400 by UPI");
- structural: the only amount, with a sale-wide phrase ("500 fully paid", "worth 500 on credit");
- answer:     the shopkeeper's reply to a question about that one field;
- derived:    calculated by the backend from the other fields.

Milestone 2U: cash and UPI are payment METHODS. A word that only says money was paid
("paid 200", "पूरे पैसे दिए", "500 ఇచ్చాడు") does not say how, so that amount is held as "paid"
and the shopkeeper is asked "cash or UPI?". UPI is never assumed to be cash, or the reverse.
UPI is what the shopkeeper declares; nothing is verified.

Nothing is guessed. If a role is missing, conflicting or inconsistent, the result names the
single thing to ask about next, or the problem to explain. Before a preview is allowed,
every amount the shopkeeper mentioned must match one of the fields.
"""

from collections import Counter
from dataclasses import asdict, dataclass, field
from typing import Any, Literal

from app.modules.assistant.nlu import lexicon as lx
from app.modules.assistant.nlu.confirm import classify
from app.modules.assistant.nlu.roles import RoleResult, assign_roles
from app.modules.assistant.nlu.rules import Parsed

# model: the role came from the LLM (2D) for an amount with no cue word; its value is still
# grounded in the message by numbers.py.
Source = Literal["explicit", "structural", "answer", "derived", "model"]
Method = Literal["cash", "upi"]
FIELDS = ("total", "cash", "upi", "credit")
# "paid" holds an amount whose method (cash or UPI) is not known yet. It never reaches the ledger.
HOLD = "paid"
PAID_MODES = ("fully_paid", "fully_cash", "fully_upi")

_ZERO_WORDS = lx.ZERO_WORDS
_ALL_WORDS = lx.ALL_WORDS
# Single words meaning "on credit" in any language ("udhaar", "అప్పు", "उधार").
_CREDIT_WORDS = frozenset(p[0] for p in lx.ROLE_CUES["credit"] if len(p) == 1)
NOT_MENTIONED = "not mentioned"


@dataclass
class Evidence:
    paise: int
    source: Source
    text: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @staticmethod
    def from_dict(data: dict[str, Any]) -> "Evidence":
        return Evidence(int(data["paise"]), data["source"], str(data["text"]))


@dataclass
class SaleAmounts:
    fields: dict[str, Evidence] = field(default_factory=dict)
    # Amounts from the shopkeeper's messages that must each match a field before a preview.
    mentioned: list[int] = field(default_factory=list)
    unclear: bool = False  # roles could not be decided; start by asking for the total
    upi: bool = False  # UPI was mentioned
    # Repayments: how the customer paid ("cash" / "upi"), once the shopkeeper has said it.
    method: str | None = None
    method_text: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "fields": {k: v.to_dict() for k, v in self.fields.items()},
            "mentioned": list(self.mentioned),
            "unclear": self.unclear,
            "upi": self.upi,
            "method": self.method,
            "method_text": self.method_text,
        }

    @staticmethod
    def from_dict(data: dict[str, Any]) -> "SaleAmounts":
        # A state stored before 2U has no method keys, and maybe a "cash" field: still valid.
        return SaleAmounts(
            fields={k: Evidence.from_dict(v) for k, v in data.get("fields", {}).items()},
            mentioned=[int(v) for v in data.get("mentioned", [])],
            unclear=bool(data.get("unclear", False)),
            upi=bool(data.get("upi", False)),
            method=data.get("method"),
            method_text=str(data.get("method_text", "")),
        )

    def forget_mention(self, paise: int) -> None:
        """An amount the shopkeeper replaced (a correction) no longer needs explaining."""
        if paise in self.mentioned:
            self.mentioned.remove(paise)


@dataclass
class Resolution:
    fields: dict[str, Evidence]  # including derived fields
    # remainder: a sale the LLM helped read has an unpaid rest; udhaar or cash / UPI? (2D)
    ask: Literal["total", "paid", "method", "repayment", "remainder"] | None = None
    problem: str | None = None  # an error code for replies.py
    detail: dict[str, Any] = field(default_factory=dict)

    @property
    def complete(self) -> bool:
        return self.ask is None and self.problem is None


def _mode_text(parsed: Parsed, mode: str) -> str:
    for cue in parsed.cues:
        if cue.kind == "mode" and cue.value == mode:
            return parsed.raw[parsed.tokens[cue.start].start : parsed.tokens[cue.end - 1].end]
    return mode.replace("_", " ")


def said_method(parsed: Parsed) -> Method | None:
    """The one payment method named in a message (a method word, with or without an amount)."""
    if parsed.upi and not parsed.cash_said:
        return "upi"
    if parsed.cash_said and not parsed.upi:
        return "cash"
    return None


# --- Sales -------------------------------------------------------------------------------


def _single_amount(parsed: Parsed, r: RoleResult, walk_in: bool, amounts: SaleAmounts) -> None:
    n = r.mention.paise
    modes = parsed.modes
    paid_modes = [m for m in PAID_MODES if m in modes]
    on_credit = "all_credit" in modes

    method: str | None = None
    for candidate, words in (("cash", r.role == "cash" or "fully_cash" in modes),
                             ("upi", r.role == "upi" or "fully_upi" in modes)):
        if words:
            if method is not None:
                amounts.unclear = True  # "500 cash by UPI": which?
                return
            method = candidate

    cue: Source = "model" if r.from_model else "explicit"
    total = Evidence(n, cue if r.role == "total" or r.with_total else "structural", r.evidence)
    if paid_modes and on_credit:
        amounts.unclear = True
    elif on_credit and r.role in (None, "total", "credit"):
        text = _mode_text(parsed, "all_credit")
        amounts.fields.update(total=total, cash=Evidence(0, "structural", text), upi=Evidence(0, "structural", text))
    elif (paid_modes or walk_in or r.with_total) and r.role in (None, "total", "cash", "upi", "paid"):
        # Paid in full (a walk-in sale has no customer to owe money). The method is the one
        # said, else it is asked.
        text = _mode_text(parsed, paid_modes[0]) if paid_modes else ("walk-in sale" if walk_in else r.evidence)
        amounts.fields["total"] = total
        if method is not None:
            source: Source = cue if r.role == method else "structural"
            amounts.fields[method] = Evidence(n, source, r.evidence if source == "explicit" else text)
        else:
            amounts.fields[HOLD] = Evidence(n, "structural", text)
    elif r.role in (*FIELDS, HOLD):
        amounts.fields[r.role] = Evidence(n, cue, r.evidence)
    else:
        amounts.unclear = True


def ground_sale(parsed: Parsed, *, walk_in: bool) -> SaleAmounts:
    results = assign_roles(parsed)
    amounts = SaleAmounts(upi=parsed.upi)
    amounts.mentioned = [r.mention.paise for r in results]

    if any(r.conflict for r in results):
        amounts.unclear = True
        return amounts

    if len(results) == 1:
        _single_amount(parsed, results[0], walk_in, amounts)
        if amounts.unclear:
            amounts.fields = {}
        return amounts

    for r in results:
        if r.role is None or r.role in amounts.fields:
            amounts.unclear = True  # no role, or two amounts claim the same field
        else:
            amounts.fields[r.role] = Evidence(r.mention.paise, "model" if r.from_model else "explicit", r.evidence)
    if amounts.unclear:
        amounts.fields = {}  # roles are not trustworthy; ask field by field
    return amounts


def resolve(amounts: SaleAmounts) -> Resolution:
    f = {k: v for k, v in amounts.fields.items() if v.source != "derived"}
    total, cash, upi, credit, held = (f.get(k) for k in (*FIELDS, HOLD))

    if total is not None and total.paise <= 0:
        return Resolution(f, problem="SALE_TOTAL_NOT_POSITIVE")
    if total is None:
        if credit is not None and (cash is not None or upi is not None) and held is None:
            paid = (cash.paise if cash else 0) + (upi.paise if upi else 0)
            total = f["total"] = Evidence(paid + credit.paise, "derived", "cash + UPI + credit")
        else:
            return Resolution(f, ask="total")

    t = total.paise
    c, u = (cash.paise if cash else 0), (upi.paise if upi else 0)
    h, r = (held.paise if held else 0), (credit.paise if credit else 0)
    detail = {"total_paise": t, "cash_paise": c, "upi_paise": u}
    if c > t:
        return Resolution(f, problem="CASH_EXCEEDS_TOTAL", detail=detail)
    if u > t:
        return Resolution(f, problem="UPI_EXCEEDS_TOTAL", detail=detail)
    if c + u + h > t:
        return Resolution(f, problem="PAID_EXCEEDS_TOTAL", detail={"total_paise": t, "paid_paise": c + u + h})
    if credit is not None and r > t:
        return Resolution(f, problem="CREDIT_EXCEEDS_TOTAL", detail={"total_paise": t, "credit_paise": r})
    if credit is not None and c + u + h + r > t:
        return Resolution(f, problem="AMOUNTS_DONT_ADD_UP", detail={"total": t, "cash": c, "upi": u, "credit": r})

    if held is not None:
        # An amount was paid but the shopkeeper did not say how: cash or UPI? Never assumed.
        # Whatever the answer, the amounts are the same, so an amount that can never fit is
        # explained first.
        unexplained = _unexplained(amounts.mentioned, [t, c, u, h, r if credit is not None else t - c - u - h])
        if unexplained is not None:
            return Resolution(f, problem="UNEXPLAINED_AMOUNT", detail={"amount_paise": unexplained})
        return Resolution(f, ask="method", detail={"amount_paise": h, "held": True})

    if credit is not None:
        remainder = t - r - c - u
        if remainder > 0:
            if cash is not None and upi is not None:
                return Resolution(
                    f, problem="AMOUNTS_DONT_ADD_UP", detail={"total": t, "cash": c, "upi": u, "credit": r}
                )
            unexplained = _unexplained(amounts.mentioned, [t, c, u, r, remainder])
            if unexplained is not None:
                return Resolution(f, problem="UNEXPLAINED_AMOUNT", detail={"amount_paise": unexplained})
            # The rest was paid now, but how? Ask instead of calling it cash.
            return Resolution(f, ask="method", detail={"amount_paise": remainder, "held": False})
    else:
        if cash is None and upi is None:
            return Resolution(f, ask="paid")
        remainder = t - c - u
        if remainder > 0 and any(v.source == "model" for v in f.values()):
            # The LLM helped read this sale, so the unpaid rest is never assumed to be udhaar
            # (only the shopkeeper's words make it udhaar): ask. Amounts that can never fit are
            # explained first.
            unexplained = _unexplained(amounts.mentioned, [t, c, u, remainder])
            if unexplained is not None:
                return Resolution(f, problem="UNEXPLAINED_AMOUNT", detail={"amount_paise": unexplained})
            return Resolution(f, ask="remainder", detail={"amount_paise": remainder, "held": False})
        f["credit"] = Evidence(remainder, "derived", "total − cash − UPI")
    if cash is None:
        f["cash"] = Evidence(0, "derived", NOT_MENTIONED)
    if upi is None:
        f["upi"] = Evidence(0, "derived", NOT_MENTIONED)

    # Every amount the shopkeeper said must be one of the fields (each used once).
    unexplained = _unexplained(amounts.mentioned, [v.paise for v in f.values()])
    if unexplained is not None:
        return Resolution(f, problem="UNEXPLAINED_AMOUNT", detail={"amount_paise": unexplained})
    return Resolution(f)


def _unexplained(mentioned: list[int], values: list[int]) -> int | None:
    """The first mentioned amount that matches none of the field values (each used once)."""
    remaining = Counter(values)
    for value in mentioned:
        if remaining[value] > 0:
            remaining[value] -= 1
        else:
            return value
    return None


def answer_total(parsed: Parsed) -> Evidence | None:
    """Read a reply to "How much was the total?"."""
    values = parsed.money
    if len(values) == 1:
        return Evidence(values[0].paise, "answer", values[0].text)
    return None


def answer_paid(parsed: Parsed, amounts: SaleAmounts) -> dict[str, Evidence] | None:
    """Read a reply to "How much was paid now, in cash or UPI?". Returns the fields it sets."""
    results = assign_roles(parsed)
    if results:
        out: dict[str, Evidence] = {}
        for r in results:
            key = {None: HOLD, "paid": HOLD, "cash": "cash", "upi": "upi", "credit": "credit"}.get(r.role, "")
            if not key or key in out or r.conflict:
                return None
            if key == HOLD and len(results) == 1 and (method := said_method(parsed)) is not None:
                key = method  # "500, UPI": the method word is not next to the amount
            out[key] = Evidence(r.mention.paise, "answer", r.evidence)
        return out
    words = set(parsed.words)
    if words & _ZERO_WORDS or "all_credit" in parsed.modes or words & _CREDIT_WORDS:
        return {"cash": Evidence(0, "answer", parsed.raw), "upi": Evidence(0, "answer", parsed.raw)}
    total = amounts.fields.get("total")
    paid_in_full = words & _ALL_WORDS or any(m in parsed.modes for m in PAID_MODES) or classify(parsed.raw) == "yes"
    if total is not None and paid_in_full:
        return {said_method(parsed) or HOLD: Evidence(total.paise, "answer", parsed.raw)}
    return None


def answer_remainder(parsed: Parsed) -> str | None:
    """Read a reply to "Is the rest udhaar, or was it paid in cash or UPI?": "credit", "cash",
    "upi", or None if unclear. A bare "yes" is unclear for an either-or question."""
    words = set(parsed.words)
    credit = bool(words & _CREDIT_WORDS) or "all_credit" in parsed.modes
    method = said_method(parsed)
    if credit and method is None:
        return "credit"
    if method is not None and not credit:
        return method
    return None


def apply_method(amounts: SaleAmounts, method: Method, detail: dict[str, Any], answer_text: str) -> None:
    """The shopkeeper said how an amount was paid: move it into the cash or UPI field."""
    held = amounts.fields.pop(HOLD, None)
    amount = held.paise if held is not None else int(detail.get("amount_paise", 0))
    existing = amounts.fields.get(method)
    if existing is not None and existing.source != "derived" and existing.paise:
        # "300 cash", then the rest was cash too: one cash field for both amounts.
        amounts.forget_mention(existing.paise)
        if held is not None:
            amounts.forget_mention(held.paise)
        text = f"{existing.text} + {held.text if held else answer_text}; {answer_text}"
        amounts.fields[method] = Evidence(existing.paise + amount, "answer", text)
        return
    text = f"{held.text}; {answer_text}" if held is not None else answer_text
    amounts.fields[method] = Evidence(amount, "answer", text)


# --- Repayments ----------------------------------------------------------------------------


def ground_repayment(parsed: Parsed) -> SaleAmounts:
    """A repayment has one amount and one method. Every other amount must be explained."""
    results = assign_roles(parsed)
    amounts = SaleAmounts(upi=parsed.upi)
    amounts.mentioned = [r.mention.paise for r in results]
    if len(results) == 1:
        r = results[0]
        # The only amount in a payment message is the payment: structural unless a payment
        # cue sits right next to it ("paid 200", "200 చెల్లించాడు", "300 चुकाए").
        # A debt word next to it ("udhaar ke 300 chukaye", "అప్పు 200 తీర్చాడు") says what is
        # being paid off, so it also marks the payment. A "total" word is unclear: ask.
        if r.role in (None, "paid", "credit", "cash", "upi"):
            source: Source = "structural" if r.role is None else ("model" if r.from_model else "explicit")
            amounts.fields["repayment"] = Evidence(r.mention.paise, source, r.evidence)
            if r.role in ("cash", "upi"):
                amounts.method, amounts.method_text = r.role, r.evidence
        else:
            amounts.unclear = True
    elif results:
        amounts.unclear = True  # several amounts: ask which one was paid
    if amounts.method is None and (method := said_method(parsed)) is not None:
        # "paid by UPI" names the method for the whole message.
        amounts.method, amounts.method_text = method, parsed.raw
    return amounts


def resolve_repayment(amounts: SaleAmounts) -> Resolution:
    f = {k: v for k, v in amounts.fields.items() if k == "repayment"}
    payment = f.get("repayment")
    if payment is None:
        return Resolution(f, ask="repayment")
    if payment.paise <= 0:
        return Resolution(f, problem="REPAYMENT_NOT_POSITIVE")
    for value in amounts.mentioned:
        if value != payment.paise:
            return Resolution(f, problem="UNEXPLAINED_AMOUNT", detail={"amount_paise": value})
    if amounts.method is None:
        # "paid 500" without cash or UPI: ask. Never assumed to be cash.
        return Resolution(f, ask="method", detail={"amount_paise": payment.paise, "held": False})
    return Resolution(f)


def answer_repayment(parsed: Parsed) -> tuple[Evidence | None, Method | None]:
    """Read a reply to "How much did the customer pay?": the amount, and a method if said."""
    values = parsed.money
    if len(values) == 1:
        return Evidence(values[0].paise, "answer", values[0].text), said_method(parsed)
    return None, None
