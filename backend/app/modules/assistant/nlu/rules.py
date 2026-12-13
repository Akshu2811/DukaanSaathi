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
# Round 3 Module 2 (L2): "purchase" (stock the shop bought), "expense" (Module 3; answered as
# not supported yet) and "ambiguous" (mixed signals: the assistant asks, nothing is started).
Intent = Literal["sale", "repayment", "query", "greeting", "unknown", "purchase", "expense", "ambiguous"]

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
    # Round 3 Module 1: stock-question words
    | lx.STOCK_WORDS
    | lx.LOW_WORDS
    | lx.PRODUCT_WORDS
    # Round 3 Module 2: purchase, supplier and expense words
    | lx.FIRST_PERSON
    | lx.BUY_VERBS
    | lx.PURCHASE_WORDS
    | lx.SUPPLIER_WORDS
    | lx.SUPPLIER_BEFORE
    | lx.SUPPLIER_AFTER
    | lx.EXPENSE_WORDS
    | lx.STRONG_SALE_WORDS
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
    # A name keeps two words. When a third name word was typed just before them ("Ramesh" in
    # "Ramesh Ramesh Seth paid 100"), it is kept here so the dialogue can try the three-word name
    # by exact match before the two-word one. Never used for suggestions.
    name_before: str | None = None
    walk_in: bool = False
    # Round 3 Module 2: the supplier named in a purchase ("from Sharma Traders"), as written.
    supplier_name: str | None = None
    modes: set[str] = field(default_factory=set)
    upi: bool = False
    # A read-only question, an alias statement or a registration request (nlu/requests.py).
    request: Any = None
    # Milestone 2D: roles the LLM proposed for amounts that have no cue word, keyed by the
    # mention's token index (only total or paid; never udhaar or a payment method). Validated
    # and grounded by nlu/llm.py; empty when the LLM was not used.
    model_roles: dict[int, str] = field(default_factory=dict)
    extractor: str = "rules"  # "rules" or "rules+llm"
    # A read-only question the LLM proposed for a message the rules could not read at all
    # (nlu/llm.py, `question_fallback`). The dialogue uses it only when nothing is in progress.
    fallback_request: Any = None
    # Day 2 (D-03): why an "ambiguous" message is ambiguous, when the chat can ask a pointed
    # question. "expense_or_payment": a payment word with an expense category and no person.
    clarify: str | None = None
    # Day 2 (D-03): the name the parser set aside in an "expense_or_payment" message because it is
    # made only of category words ("Auto paid 200"). The dialogue checks it against registered
    # customers (exact match) before asking; the parser never reads the database.
    clarify_name: str | None = None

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


def word_before_name(tokens: list[Token], name: list[str]) -> str | None:
    """The single name word typed just before a two-word name, or None."""
    if len(name) != 2:
        return None
    for i in range(1, len(tokens) - 1):
        if tokens[i].text == name[0] and tokens[i + 1].text == name[1]:
            if _name_word(tokens[i - 1]) and not (i >= 2 and _name_word(tokens[i - 2])):
                return tokens[i - 1].text
            return None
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


# English first-person words must come shortly before the buy verb ("I bought", "we have just
# purchased"); Hindi "मैंने" and Telugu verbs carry the person, so word order does not matter.
_ENGLISH_FIRST_PERSON = frozenset({"i", "i've", "ive", "we", "we've", "weve"})
_FIRST_PERSON_WINDOW = 3


def purchase_signal(tokens: list[Token], words: set[str]) -> bool:
    """Explicit buying language from the shop's side (L2). A product name and an amount are
    never enough, and Round 2 sale words ("Ramesh bought", "खरीदा") stay sale words."""
    if words & lx.PURCHASE_WORDS:
        return True
    if words & (lx.FIRST_PERSON - _ENGLISH_FIRST_PERSON) and words & lx.BUY_VERBS:
        return True
    for i, t in enumerate(tokens):
        if t.text in lx.BUY_VERBS and any(
            tokens[j].text in _ENGLISH_FIRST_PERSON for j in range(max(0, i - _FIRST_PERSON_WINDOW), i)
        ):
            return True
    return bool(words & lx.SUPPLIER_WORDS) and bool(words & lx.BUY_VERBS)


def extract_supplier(tokens: list[Token]) -> str | None:
    """"from Sharma Traders", "शर्मा जी से", "శర్మ నుండి". None when no supplier is named."""
    for i, t in enumerate(tokens):
        if t.text in lx.SUPPLIER_AFTER:
            names = []
            j = i + 1
            while j < len(tokens) and len(names) < 3 and _name_word(tokens[j]):
                names.append(tokens[j].text)
                j += 1
            if names:
                return capitalize(" ".join(names))
        if t.text in lx.SUPPLIER_BEFORE:
            k = i
            while k > 0 and tokens[k - 1].text in lx.HONORIFICS:  # "शर्मा जी से"
                k -= 1
            names = _names_before(tokens, k)
            if names:
                return capitalize(" ".join(names))
    return None


def category_forms(raw: str, tokens: list[Token]) -> set[str]:
    """The message's words as category words are compared (Day 2, D-03 / D-09): every token,
    each pair of neighbouring words joined (normalisation splits "ట్రాన్స్‌పోర్ట్" at its zero-width
    non-joiner), and each Telugu word without a case suffix ("ఎలక్ట్రిసిటీకి" → "ఎలక్ట్రిసిటీ").
    Used for expense and category words only; customer names keep the Round 2 rules."""
    forms = {t.text for t in tokens}
    words = [t for t in tokens if t.is_word]
    forms |= {a.text + b.text for a, b in zip(words, words[1:]) if a.end == b.start or raw[a.end:b.start].isspace()}
    for word in [t.text for t in words]:
        for suffix in lx.NAME_SUFFIXES:
            if word.endswith(suffix) and len(word) > len(suffix) + 1:
                forms.add(word[: -len(suffix)])
    return forms


# Day 2 (final correction): words after which a name is "for / to <it>", not the one who paid
# ("Paid 200 for transport", "ఆటో కి 200 ఇచ్చారు", "ट्रांसपोर्ट के लिए 200 दिए").
_FOR_WORDS = frozenset({"for", "to", "on", "ki", "ko", "ke", "kosam", "को", "के", "की", "कि", "लिए", "కి", "కు", "కోసం"})


def _subject_name(tokens: list[Token], name: list[str]) -> bool:
    """Whether the name opens the message as the one who paid ("Transport paid 200"), not as
    what was paid for. Only such a name is checked against registered customers (D-03)."""
    if not name or [t.text for t in tokens[: len(name)]] != name:
        return False
    return len(tokens) == len(name) or tokens[len(name)].text not in _FOR_WORDS


def _first_person_before(tokens: list[Token], verbs: frozenset[str]) -> bool:
    """An English first-person word shortly before one of the verbs ("I paid", "we have spent")."""
    return any(
        t.text in verbs
        and any(tokens[j].text in _ENGLISH_FIRST_PERSON for j in range(max(0, i - _FIRST_PERSON_WINDOW), i))
        for i, t in enumerate(tokens)
    )


def shop_paid(tokens: list[Token], words: set[str]) -> bool:
    """The speaker says the shop paid or spent: "I paid", "we spent", "मैंने … दिया", "ఇచ్చాను".
    Never a customer's repayment (D-03)."""
    if words & lx.SHOP_PAY_WORDS:
        return True
    if words & (lx.FIRST_PERSON - _ENGLISH_FIRST_PERSON) and words & (lx.PAY_WORDS | lx.SPEND_VERBS):
        return True
    return _first_person_before(tokens, lx.PAY_WORDS | lx.SPEND_VERBS)


def _intent_l2(tokens: list[Token], words: set[str], walk_in: bool, forms: set[str] | None = None) -> Intent | None:
    """Purchase, expense or ambiguous; None leaves the Round 2 intent rules in charge."""
    purchase = purchase_signal(tokens, words)
    supplier_only = bool(words & lx.SUPPLIER_WORDS) and not purchase
    expense = bool((forms if forms is not None else words) & lx.EXPENSE_WORDS)
    if not (purchase or expense or supplier_only):
        return None
    selling = bool(words & (lx.STRONG_SALE_WORDS | lx.REPAYMENT_WORDS)) or walk_in
    if supplier_only or (purchase and expense) or selling:
        return "ambiguous"
    return "expense" if expense else "purchase"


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
    forms = category_forms(raw, tokens)
    # Day 2 (final correction): "spent" / "spend" are never part of a customer's name
    # ("spent 200 on transport" was a sale to "Spent"; "Ramesh spent 500" had the surname "Spent").
    name = [w for w in extract_name(tokens) if w not in lx.SPEND_VERBS]
    # Day 2 (D-03 / D-09), narrowed after review: which of the name's words are category words.
    # A name with any other word ("Auto Ramesh", "Power Ravi") is a customer's name, and its
    # category word does not count as the speaker naming a category. A name made only of category
    # words ("transport", "auto") may still be a customer ("auto 200" stays a sale to "Auto").
    category_vocabulary = lx.ALL_CATEGORY_WORDS | lx.EXPENSE_WORDS
    name_category = [bool(category_forms(w, tokenize(w)) & category_vocabulary) for w in name]
    name_has_category = any(name_category) or "".join(name) in category_vocabulary
    # A Telugu name split at its zero-width non-joiner ("ట్రాన్స్ పోర్ట్") is one category word.
    name_all_category = bool(name) and (all(name_category) or "".join(name) in category_vocabulary)
    joined_name = " ".join(name)
    name_forms = category_forms(joined_name, tokenize(joined_name)) if name_has_category else set()
    category_said = bool(forms & lx.ALL_CATEGORY_WORDS - (set() if name_all_category else name_forms))
    money_mentions = money(mentions)
    modes = {c.value for c in cues if c.kind == "mode"}
    upi = any(c.value in ("upi", "fully_upi") for c in cues)
    if name:
        walk_in = False  # a named customer is never a walk-in

    sale_cue = bool(words & lx.SALE_WORDS) or bool(modes) or walk_in
    supplier_name = None
    clarify = None
    l2 = _intent_l2(tokens, words, walk_in, forms)
    if l2 is None and words & lx.SPEND_VERBS:
        if shop_paid(tokens, words):
            l2 = "expense"  # "I spent 200 on transport" (D-03)
        elif not name and not words & (lx.SALE_WORDS | lx.STRONG_SALE_WORDS | lx.REPAYMENT_WORDS):
            # "spent 200 on transport": no speaker and no customer. The shop's expense, or a
            # customer's? Asked, like "Paid 200 for transport". "Ramesh spent 500" keeps Round 2.
            l2, clarify = "ambiguous", "expense_or_payment"

    if l2 is None and category_said and not (words & (lx.SALE_WORDS | lx.STRONG_SALE_WORDS | lx.REPAYMENT_WORDS)):
        if shop_paid(tokens, words):
            l2 = "expense"  # "I paid 200 for transport", "ఆటో కి 200 ఇచ్చాను"
        elif words & lx.PAY_WORDS:
            # "Paid 200 for transport": the shop's expense, or a customer's payment? Asked (D-03).
            l2, clarify = "ambiguous", "expense_or_payment"
    clarify_name = None
    if l2 == "expense" and name_has_category:
        name = []  # D-09 / Module 3: in an expense, "ఎలక్ట్రిసిటీ బిల్", "transport" name the expense
    elif clarify is not None and name_all_category:
        # D-03: set aside, never a customer here. Only a name that opens the message as the one who
        # paid ("Auto paid 200", "Transport paid 200") is checked against registered customers (exact
        # match) by the dialogue; after "for / to" ("Paid 200 for transport") it is always asked,
        # even when a customer has that name.
        clarify_name = capitalize(" ".join(name)) if _subject_name(tokens, name) else None
        name = []
    if l2 is not None:
        intent: Intent = l2
        if l2 == "purchase":
            # A name in a purchase is the supplier's, never a customer's.
            supplier_name = extract_supplier(tokens) or (capitalize(" ".join(name)) if name else None)
            name, walk_in = [], False
    elif words & lx.REPAYMENT_WORDS or (not sale_cue and words & lx.PAY_WORDS and name):
        intent = "repayment"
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
        name_before=capitalize(before) if (before := word_before_name(tokens, name)) else None,
        walk_in=walk_in,
        supplier_name=supplier_name,
        modes=modes,
        upi=upi,
        clarify=clarify,
        clarify_name=clarify_name,
    )
