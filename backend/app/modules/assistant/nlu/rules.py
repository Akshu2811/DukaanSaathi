"""Rule-based parser for English, Hindi and Telugu (native script and common romanized forms).

It reports what the message says, without deciding anything financial:
- the intent (sale, repayment, read-only query, greeting, unknown),
- the customer name (as written) or walk-in,
- every number (numbers.py) and every cue phrase near them (role cues and sale modes),
- whether UPI or another unsupported payment method was mentioned.
roles.py and grounding.py then decide which amount is which field, or ask.

Names are found by each language's grammar: English "X bought / paid", Hindi postpositions
after the name ("रमेश को", "Ramesh ne"), Telugu suffixes attached to it ("రమేష్‌కి",
"సురేష్ గారు"), or the words at the start of the message.
"""

import re
from dataclasses import dataclass, field
from typing import Any, Literal

from app.modules.assistant.nlu import lexicon as lx
from app.modules.assistant.nlu.numbers import NUMBER_WORDS, Mention, find_numbers, money
from app.modules.assistant.nlu.tokens import Token, normalize_text, tokenize
from app.modules.customers.transliterate import detect_script

# cash / upi: how the money was paid. paid: that it was paid, method not said (asked, 2U).
Role = Literal["total", "cash", "upi", "credit", "paid"]
Mode = Literal["fully_paid", "fully_cash", "fully_upi", "all_credit"]
Intent = Literal["sale", "repayment", "query", "greeting", "unknown"]

# Kept for roles.py / grounding.py.
ROLE_CUES = lx.ROLE_CUES
MODE_CUES = lx.MODE_CUES
# When a mode phrase is used as a role cue (more than one amount), this is its role.
MODE_ROLE: dict[str, Role] = {
    "fully_paid": "paid",
    "fully_cash": "cash",
    "fully_upi": "upi",
    "all_credit": "credit",
}

# Every word the lexicons know. A known word is never taken as a customer name.
_KNOWN = (
    lx.STOP
    | lx.SALE_WORDS
    | lx.REPAYMENT_WORDS
    | lx.PAY_WORDS
    | lx.QUERY_WORDS
    | lx.GREETING_WORDS
    | lx.NAME_MARKERS
    | lx.YES
    | lx.NO
    | lx.CANCEL
    | lx.ZERO_WORDS
    | lx.ALL_WORDS
    | NUMBER_WORDS
    # milestone 2C: question, record and alias words
    | lx.QUESTION_WORDS
    | lx.BALANCE_WORDS
    | lx.HISTORY_WORDS
    | lx.SUMMARY_WORDS
    | lx.TODAY_WORDS
    | lx.SALES_TOPIC_WORDS
    | lx.TOOK_WORDS
    | lx.REGISTER_WORDS
    | lx.NEW_WORDS
    | lx.CUSTOMER_WORDS
    | lx.SURNAME_WORDS
    | lx.REMEMBER_WORDS
    | lx.SPELLING_WORDS
    | lx.HONORIFICS
    | lx.QUERY_FILLER
    | frozenset(w for p in (*lx.ALIAS_BEFORE, *lx.ALIAS_AFTER) for w in p)
    | frozenset(w for group in (*lx.ROLE_CUES.values(), *lx.MODE_CUES.values(), lx.WALK_IN) for p in group for w in p)
)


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
    # A read-only question, an alias statement or a registration request (nlu/requests.py).
    request: Any = None
    # Milestone 2D: roles the LLM proposed for amounts that have no cue word, keyed by the
    # mention's token index (only total or paid; never udhaar or a payment method). Validated
    # and grounded by nlu/llm.py; empty when the LLM was not used.
    model_roles: dict[int, str] = field(default_factory=dict)
    extractor: str = "rules"  # "rules" or "rules+llm"

    @property
    def money(self) -> list[Mention]:
        return money(self.mentions)

    @property
    def cash_said(self) -> bool:
        """An explicit cash word ("cash", "नकद", "నగదు"), not just "paid"."""
        return any(c.value in ("cash", "fully_cash") for c in self.cues)

    @property
    def phone(self) -> str | None:
        """The digits of the first phone-like number (10 or more digits), if any."""
        for m in self.mentions:
            if m.kind == "phone":
                return re.sub(r"\D", "", m.text)
        if not self.words:
            # Only digits, spaces and signs: "+91 98765 43210" spoken in groups.
            digits = re.sub(r"\D", "", self.raw)
            if 10 <= len(digits) <= 13:
                return digits
        return None

    @property
    def words(self) -> list[str]:
        return [t.text for t in self.tokens if t.is_word]


def _match_phrases(
    tokens: list[Token], phrases: list[tuple[str, ...]], taken: set[int]
) -> list[tuple[int, int, tuple[str, ...]]]:
    """Non-overlapping matches (start, end, phrase), longest first. '-' between words is ignored."""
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


def is_name_word(text: str) -> bool:
    return len(text) >= 2 and text[0].isalpha() is not False and text not in _KNOWN and not text[0].isdigit()


def _name_word(token: Token) -> bool:
    return token.is_word and is_name_word(token.text)


def _names_before(tokens: list[Token], i: int) -> list[str]:
    """Up to two name words ending just before index i."""
    names: list[str] = []
    j = i - 1
    while j >= 0 and len(names) < 2 and _name_word(tokens[j]):
        names.insert(0, tokens[j].text)
        j -= 1
    return names


def _names_after(tokens: list[Token], i: int) -> list[str]:
    names: list[str] = []
    j = i
    while j < len(tokens) and len(names) < 2 and _name_word(tokens[j]):
        names.append(tokens[j].text)
        j += 1
    return names


def strip_name_suffix(word: str) -> str | None:
    """Telugu "రమేష్కి" → "రమేష్". None if the word has no name suffix."""
    for suffix in lx.NAME_SUFFIXES:
        if word.endswith(suffix) and len(word) > len(suffix) + 1:
            stem = word[: -len(suffix)]
            if is_name_word(stem):
                return stem
    return None


def extract_name(tokens: list[Token]) -> list[str]:
    # 1. A marker after the name: "Ramesh bought", "रमेश को", "Ramesh ne", "సురేష్ గారు".
    for i, t in enumerate(tokens):
        if t.text in lx.NAME_MARKERS:
            names = _names_before(tokens, i)
            if names:
                return names
    # 2. A Telugu suffix attached to the name: "రమేష్కి", "సురేష్ రెడ్డికి".
    for i, t in enumerate(tokens):
        if t.is_word and t.text not in _KNOWN:
            stem = strip_name_suffix(t.text)
            if stem:
                before = _names_before(tokens, i)[-1:]
                return before + [stem]
    # 3. "sale to X", "customer X".
    for i, t in enumerate(tokens):
        if t.text in {"to", "for", "customer", "ग्राहक", "కస్టమర్"} and i + 1 < len(tokens):
            names = _names_after(tokens, i + 1)
            if names:
                return names
    # 4. Words at the start: "Ramesh 500 credit", "రమేష్ 500 అప్పు".
    return _names_after(tokens, 0)


def capitalize(name: str) -> str:
    return " ".join(part[:1].upper() + part[1:] for part in name.split())


def parse(text: str) -> Parsed:
    raw = normalize_text(text)
    tokens = tokenize(raw)
    script = detect_script(raw) if any(t.is_word for t in tokens) else "latin"
    mentions = find_numbers(raw, tokens)
    number_tokens = {i for m in mentions if m.kind != "other" for i in range(m.start, m.end)}

    taken = set(number_tokens)
    cues: list[Cue] = []
    for mode, phrases in lx.MODE_CUES.items():
        cues += [Cue("mode", mode, s, e) for s, e, _ in _match_phrases(tokens, phrases, taken)]
    walk_in = bool(_match_phrases(tokens, lx.WALK_IN, set(number_tokens)))
    for role, phrases in lx.ROLE_CUES.items():
        cues += [Cue("role", role, s, e) for s, e, _ in _match_phrases(tokens, phrases, taken)]
    cues.sort(key=lambda c: c.start)

    words = {t.text for t in tokens if t.is_word}
    name = extract_name(tokens)
    money_mentions = money(mentions)
    modes = {c.value for c in cues if c.kind == "mode"}
    upi = any(c.value in ("upi", "fully_upi") for c in cues)
    if name:
        walk_in = False  # a named customer is never a walk-in

    sale_cue = bool(words & lx.SALE_WORDS) or bool(modes) or walk_in
    if words & lx.REPAYMENT_WORDS or (not sale_cue and words & lx.PAY_WORDS and name):
        intent: Intent = "repayment"
    elif sale_cue or money_mentions:
        intent = "sale"
    elif words & lx.QUERY_WORDS:
        intent = "query"
    elif words and words <= lx.GREETING_WORDS:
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
