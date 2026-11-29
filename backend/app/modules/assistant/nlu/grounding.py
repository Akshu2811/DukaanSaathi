"""Turns the amounts in a message into sale fields, each with evidence, or a question.

Fields: total, cash (paid now), credit (udhaar). Every field carries where it came from:
- explicit:   a cue word next to the amount ("for 500", "200 cash");
- structural: the only amount, with a sale-wide phrase ("500 fully paid", "worth 500 on credit");
- answer:     the shopkeeper's reply to a question about that one field;
- derived:    calculated by the backend from the other two fields.

Nothing is guessed. If a role is missing, conflicting or inconsistent, the result names the
single field to ask about next, or the problem to explain. Before a preview is allowed,
every amount the shopkeeper mentioned must match one of the fields.
"""

from collections import Counter
from dataclasses import asdict, dataclass, field
from typing import Any, Literal

from app.modules.assistant.nlu import lexicon as lx
from app.modules.assistant.nlu.confirm import classify
from app.modules.assistant.nlu.roles import assign_roles
from app.modules.assistant.nlu.rules import Parsed

Source = Literal["explicit", "structural", "answer", "derived"]
FIELDS = ("total", "cash", "credit")

_ZERO_WORDS = lx.ZERO_WORDS
_ALL_WORDS = lx.ALL_WORDS
# Single words meaning "on credit" in any language ("udhaar", "అప్పు", "उधार").
_CREDIT_WORDS = frozenset(p[0] for p in lx.ROLE_CUES["credit"] if len(p) == 1)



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
    upi: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "fields": {k: v.to_dict() for k, v in self.fields.items()},
            "mentioned": list(self.mentioned),
            "unclear": self.unclear,
            "upi": self.upi,
        }

    @staticmethod
    def from_dict(data: dict[str, Any]) -> "SaleAmounts":
        return SaleAmounts(
            fields={k: Evidence.from_dict(v) for k, v in data.get("fields", {}).items()},
            mentioned=[int(v) for v in data.get("mentioned", [])],
            unclear=bool(data.get("unclear", False)),
            upi=bool(data.get("upi", False)),
        )


@dataclass
class Resolution:
    fields: dict[str, Evidence]  # including derived fields
    ask: Literal["total", "cash", "repayment"] | None = None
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


def ground_sale(parsed: Parsed, *, walk_in: bool) -> SaleAmounts:
    results = assign_roles(parsed)
    amounts = SaleAmounts(upi=parsed.upi or any(r.role == "upi" for r in results))
    # UPI-cued amounts are not recorded: UPI is not supported yet, and is never treated as cash.
    usable = [r for r in results if r.role != "upi"]
    amounts.mentioned = [r.mention.paise for r in usable]

    if any(r.conflict for r in usable):
        amounts.unclear = True
        return amounts

    if len(results) == 1 and usable:
        r = usable[0]
        n = r.mention.paise
        fully, on_credit = "fully_paid" in parsed.modes, "all_credit" in parsed.modes
        if fully and on_credit:
            amounts.unclear = True
        elif fully and r.role in (None, "total", "cash"):
            amounts.fields["total"] = Evidence(n, "explicit" if r.role == "total" else "structural", r.evidence)
            amounts.fields["cash"] = Evidence(n, "structural", _mode_text(parsed, "fully_paid"))
        elif on_credit and r.role in (None, "total", "credit"):
            amounts.fields["total"] = Evidence(n, "explicit" if r.role == "total" else "structural", r.evidence)
            amounts.fields["cash"] = Evidence(0, "structural", _mode_text(parsed, "all_credit"))
        elif walk_in and r.role in (None, "total", "cash"):
            # A walk-in sale has no customer to owe money, so it is paid in full.
            amounts.fields["total"] = Evidence(n, "explicit" if r.role == "total" else "structural", r.evidence)
            amounts.fields["cash"] = Evidence(n, "structural", "walk-in sale")
        elif r.role in FIELDS:
            amounts.fields[r.role] = Evidence(n, "explicit", r.evidence)
        else:
            amounts.unclear = True
        return amounts

    for r in usable:
        if r.role is None:
            amounts.unclear = True
        elif r.role in amounts.fields:
            amounts.unclear = True  # two amounts claim the same field
        else:
            amounts.fields[r.role] = Evidence(r.mention.paise, "explicit", r.evidence)
    if amounts.unclear:
        amounts.fields = {}  # roles are not trustworthy; ask field by field
    return amounts


def resolve(amounts: SaleAmounts) -> Resolution:
    f = {k: v for k, v in amounts.fields.items() if v.source != "derived"}
    total, cash, credit = f.get("total"), f.get("cash"), f.get("credit")

    if total is not None and total.paise <= 0:
        return Resolution(f, problem="SALE_TOTAL_NOT_POSITIVE")

    if total and cash and credit:
        if cash.paise + credit.paise != total.paise:
            return Resolution(f, problem="AMOUNTS_DONT_ADD_UP",
                              detail={"total": total.paise, "cash": cash.paise, "credit": credit.paise})
    elif total and cash:
        if cash.paise > total.paise:
            return Resolution(f, problem="CASH_EXCEEDS_TOTAL",
                              detail={"total_paise": total.paise, "cash_paise": cash.paise})
        f["credit"] = Evidence(total.paise - cash.paise, "derived", "total − cash")
    elif total and credit:
        if credit.paise > total.paise:
            return Resolution(f, problem="CREDIT_EXCEEDS_TOTAL",
                              detail={"total_paise": total.paise, "credit_paise": credit.paise})
        f["cash"] = Evidence(total.paise - credit.paise, "derived", "total − credit")
    elif cash and credit:
        f["total"] = Evidence(cash.paise + credit.paise, "derived", "cash + credit")
    elif not total:
        return Resolution(f, ask="total")
    else:
        return Resolution(f, ask="cash")

    # Every amount the shopkeeper said must be one of the fields (each used once).
    remaining = Counter(v.paise for v in f.values())
    for value in amounts.mentioned:
        if remaining[value] > 0:
            remaining[value] -= 1
        else:
            return Resolution(f, problem="UNEXPLAINED_AMOUNT", detail={"amount_paise": value})
    return Resolution(f)


def answer_for(field_name: str, parsed: Parsed, amounts: SaleAmounts) -> Evidence | None:
    """Read a reply to "How much was the total?" / "How much was paid in cash?"."""
    if parsed.upi:
        return None
    values = parsed.money
    if len(values) == 1:
        return Evidence(values[0].paise, "answer", values[0].text)
    if values:
        return None
    words = set(parsed.words)
    if field_name == "cash":
        if words & _ZERO_WORDS or "all_credit" in parsed.modes or words & _CREDIT_WORDS:
            return Evidence(0, "answer", parsed.raw)
        total = amounts.fields.get("total")
        if total and (words & _ALL_WORDS or "fully_paid" in parsed.modes or classify(parsed.raw) == "yes"):
            return Evidence(total.paise, "answer", parsed.raw)
    return None


# --- Repayments ----------------------------------------------------------------------------


def ground_repayment(parsed: Parsed) -> SaleAmounts:
    """A repayment has one field: the amount received. Every other amount must be explained."""
    results = assign_roles(parsed)
    amounts = SaleAmounts(upi=parsed.upi or any(r.role == "upi" for r in results))
    usable = [r for r in results if r.role != "upi"]
    amounts.mentioned = [r.mention.paise for r in usable]
    if len(usable) == 1 and len(results) == 1:
        r = usable[0]
        # The only amount in a payment message is the payment: structural unless a payment
        # cue sits right next to it ("paid 200", "200 చెల్లించాడు", "300 चुकाए").
        # A debt word next to it ("udhaar ke 300 chukaye", "అప్పు 200 తీర్చాడు") says what is
        # being paid off, so it also marks the payment. A "total" word is unclear: ask.
        if r.role in (None, "cash", "credit"):
            source: Source = "structural" if r.role is None else "explicit"
            amounts.fields["repayment"] = Evidence(r.mention.paise, source, r.evidence)
        else:
            amounts.unclear = True
    elif usable:
        amounts.unclear = True  # several amounts: ask which one was paid
    return amounts


def resolve_repayment(amounts: SaleAmounts) -> Resolution:
    f = {k: v for k, v in amounts.fields.items() if k == "repayment"}
    payment = f.get("repayment")
    if payment is None:
        return Resolution(f, ask="repayment")  # type: ignore[arg-type]
    if payment.paise <= 0:
        return Resolution(f, problem="REPAYMENT_NOT_POSITIVE")
    for value in amounts.mentioned:
        if value != payment.paise:
            return Resolution(f, problem="UNEXPLAINED_AMOUNT", detail={"amount_paise": value})
    return Resolution(f)


def answer_repayment(parsed: Parsed) -> Evidence | None:
    if parsed.upi:
        return None
    values = parsed.money
    if len(values) == 1:
        return Evidence(values[0].paise, "answer", values[0].text)
    return None
