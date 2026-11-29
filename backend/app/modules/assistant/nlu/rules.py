"""Rule-based English parser for milestone 2A.

It reports what the message says, without deciding anything financial:
- the intent (sale, repayment, read-only query, greeting, unknown),
- the customer name or walk-in,
- every number (numbers.py) and every cue phrase near them (role cues and sale modes),
- whether UPI or another unsupported payment method was mentioned.
roles.py and grounding.py then decide which amount is which field, or ask.
"""

from dataclasses import dataclass, field
from typing import Literal

from app.modules.assistant.nlu.numbers import NUMBER_WORDS, Mention, find_numbers, money
from app.modules.assistant.nlu.tokens import Token, normalize_text, tokenize
from app.modules.customers.transliterate import detect_script

Role = Literal["total", "cash", "credit", "upi"]
Mode = Literal["fully_paid", "all_credit"]
Intent = Literal["sale", "repayment", "query", "greeting", "unknown"]

# Cue phrases (as word tuples), longest first when matched.
ROLE_CUES: dict[Role, list[tuple[str, ...]]] = {
    "total": [("total",), ("worth",), ("for",), ("of",), ("bill",), ("amount",), ("price",),
              ("cost",), ("costing",), ("goods",), ("items",), ("saman",), ("saaman",),
              ("sale",), ("sold",), ("bought",), ("purchased",), ("took",)],
    "cash": [("cash",), ("paid",), ("pay",), ("pays",), ("gave",), ("given",), ("received",),
             ("paying",)],
    "credit": [("on", "credit"), ("credit",), ("udhaar",), ("udhar",), ("udaar",), ("due",),
               ("balance",), ("baaki",), ("baki",), ("pending",), ("later",), ("remaining",),
               ("rest",), ("owes",), ("owe",)],
    "upi": [("upi",), ("phonepe",), ("phone", "pe"), ("gpay",), ("g", "pay"), ("google", "pay"),
            ("paytm",), ("bhim",), ("online",), ("qr",)],
}  # fmt: skip
MODE_CUES: dict[Mode, list[tuple[str, ...]]] = {
    "fully_paid": [("fully", "paid"), ("paid", "in", "full"), ("paid", "full"), ("full", "payment"),
                   ("full", "paid"), ("paid", "fully"), ("cash", "sale"), ("all", "cash"),
                   ("fully", "cash"), ("full", "cash"), ("paid", "everything")],
    "all_credit": [("fully", "on", "credit"), ("all", "on", "credit"), ("on", "credit"),
                   ("all", "credit"), ("full", "credit"), ("fully", "credit"), ("on", "udhaar"),
                   ("nothing", "paid"), ("paid", "nothing"), ("no", "cash"), ("zero", "cash"),
                   ("not", "paid"), ("unpaid",), ("full", "udhaar"), ("all", "udhaar")],
}  # fmt: skip
# When a mode phrase is used as a role cue (more than one amount), this is its role.
MODE_ROLE: dict[Mode, Role] = {"fully_paid": "cash", "all_credit": "credit"}

WALK_IN = [("walk", "in"), ("walkin",), ("counter", "sale"), ("no", "customer"), ("cash", "sale")]
SALE_WORDS = frozenset({"bought", "buy", "buys", "buying", "purchased", "purchase", "took", "take",
                        "takes", "taken", "sale", "sold", "sell", "goods", "items", "saman",
                        "saaman", "worth", "bill"})  # fmt: skip
NAME_VERBS = frozenset({"bought", "buys", "buy", "purchased", "took", "takes", "taken", "got",
                        "gets", "has", "have", "had"})  # fmt: skip
REPAYMENT_WORDS = frozenset({"repaid", "repay", "repays", "repayment", "returned", "settled",
                             "cleared", "payment"})  # fmt: skip
PAY_WORDS = frozenset({"paid", "pay", "pays", "gave", "given"})
QUERY_WORDS = frozenset({"balance", "owe", "owes", "outstanding", "history", "transactions",
                         "summary", "report", "statement", "ledger", "how", "much"})  # fmt: skip
GREETING_WORDS = frozenset({"hi", "hello", "hey", "namaste", "namaskar", "help", "start",
                            "good", "morning", "evening"})  # fmt: skip

_STOP = (
    frozenset({"a", "an", "the", "to", "for", "of", "from", "by", "with", "and", "or", "but", "then",
               "also", "today", "yesterday", "now", "just", "only", "is", "was", "he", "she",
               "they", "it", "i", "we", "my", "our", "his", "her", "their", "sir", "madam",
               "please", "ok", "okay", "yes", "no", "customer", "name", "named", "sale", "sold",
               "some", "more", "rs", "rupees", "rupee", "inr", "fully", "full", "all", "on", "in",
               "nothing", "not", "zero", "walk", "walkin", "counter", "got", "gets", "has",
               "have", "had", "worth", "total", "bill", "amount", "price", "cost", "costing",
               "phone", "pe", "google", "pay", "kg", "kgs", "rice", "sugar", "oil", "dal",
               "milk", "atta", "soap", "tea", "record", "add", "new", "entry", "this", "that",
               "rest", "later", "remaining", "everything", "items", "item", "goods"})
    | SALE_WORDS
    | NAME_VERBS
    | REPAYMENT_WORDS
    | PAY_WORDS
    | QUERY_WORDS
    | GREETING_WORDS
    | NUMBER_WORDS
    | frozenset(w for phrases in ROLE_CUES.values() for p in phrases for w in p)
)  # fmt: skip


@dataclass(frozen=True)
class Cue:
    kind: Literal["role", "mode"]
    value: str  # a Role or a Mode
    start: int  # token index (inclusive)
    end: int  # token index (exclusive)


@dataclass
class Parsed:
    raw: str
    tokens: list[Token]
    script: str
    mentions: list[Mention]
    cues: list[Cue]
    intent: Intent
    first_name: str | None = None
    last_name: str | None = None
    walk_in: bool = False
    modes: set[str] = field(default_factory=set)
    upi: bool = False

    @property
    def money(self) -> list[Mention]:
        return money(self.mentions)

    @property
    def words(self) -> list[str]:
        return [t.text for t in self.tokens if t.is_word]


def _match_phrases(
    tokens: list[Token], phrases: list[tuple[str, ...]], taken: set[int]
) -> list[tuple[int, int, tuple[str, ...]]]:
    """Non-overlapping matches (start, end, phrase). '-' between words is ignored."""
    found = []
    ordered = sorted(phrases, key=len, reverse=True)
    i = 0
    while i < len(tokens):
        matched = None
        for phrase in ordered:
            j, k = i, 0
            while k < len(phrase) and j < len(tokens):
                if tokens[j].text == "-" and k > 0:
                    j += 1
                    continue
                if tokens[j].text != phrase[k] or j in taken:
                    break
                j, k = j + 1, k + 1
            if k == len(phrase):
                matched = (i, j, phrase)
                break
        if matched:
            found.append(matched)
            taken.update(range(matched[0], matched[1]))
            i = matched[1]
        else:
            i += 1
    return found


def _is_name_word(token: Token) -> bool:
    return token.is_word and len(token.text) >= 2 and token.text not in _STOP


def _name_from(tokens: list[Token], start: int, step: int) -> list[str]:
    """Up to two name words walking from `start` in direction `step`."""
    names: list[str] = []
    i = start
    while 0 <= i < len(tokens) and len(names) < 2 and _is_name_word(tokens[i]):
        names.append(tokens[i].text)
        i += step
    return names if step > 0 else list(reversed(names))


def extract_name(tokens: list[Token]) -> list[str]:
    # "X bought …", "Ramesh Kumar took …"
    for i, t in enumerate(tokens):
        if t.text in NAME_VERBS:
            names = _name_from(tokens, i - 1, -1)
            if names:
                return names
    # "sale to X", "sold to X", "customer X"
    for i, t in enumerate(tokens):
        if t.text in {"to", "customer"} and i + 1 < len(tokens):
            names = _name_from(tokens, i + 1, +1)
            if names:
                return names
    # Leading words: "Ramesh 500 credit"
    return _name_from(tokens, 0, +1)


def capitalize(name: str) -> str:
    return " ".join(part.capitalize() for part in name.split())


def parse(text: str) -> Parsed:
    raw = normalize_text(text)
    tokens = tokenize(raw)
    script = detect_script(raw) if any(t.is_word for t in tokens) else "latin"
    mentions = find_numbers(raw, tokens)
    number_tokens = {i for m in mentions for i in range(m.start, m.end)}

    taken = set(number_tokens)
    cues: list[Cue] = []
    for mode, phrases in MODE_CUES.items():
        cues += [Cue("mode", mode, s, e) for s, e, _ in _match_phrases(tokens, phrases, taken)]
    walk_in = bool(_match_phrases(tokens, WALK_IN, set(number_tokens)))
    for role, phrases in ROLE_CUES.items():
        cues += [Cue("role", role, s, e) for s, e, _ in _match_phrases(tokens, phrases, taken)]
    cues.sort(key=lambda c: c.start)

    words = {t.text for t in tokens if t.is_word}
    name = extract_name(tokens)
    money_mentions = money(mentions)
    modes = {c.value for c in cues if c.kind == "mode"}
    upi = any(c.value == "upi" for c in cues)
    if name:
        walk_in = False  # a named customer is never a walk-in

    sale_cue = bool(words & SALE_WORDS) or bool(modes) or walk_in
    if words & REPAYMENT_WORDS or (
        not sale_cue and words & PAY_WORDS and name and len(money_mentions) == 1
    ):
        intent: Intent = "repayment"
    elif sale_cue or money_mentions:
        intent = "sale"
    elif words & QUERY_WORDS:
        intent = "query"
    elif words and words <= GREETING_WORDS:
        intent = "greeting"
    else:
        intent = "unknown"

    return Parsed(
        raw=raw,
        tokens=tokens,
        script=script,
        mentions=mentions,
        cues=cues,
        intent=intent,
        first_name=capitalize(name[0]) if name else None,
        last_name=capitalize(name[1]) if len(name) > 1 else None,
        walk_in=walk_in,
        modes=modes,
        upi=upi,
    )
