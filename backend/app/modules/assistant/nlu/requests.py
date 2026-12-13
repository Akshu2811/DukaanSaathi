"""Milestone 2C requests found in a message, in English, Hindi and Telugu. Pure: no database.

- QueryRequest: a read-only question. "balance" ("How much does Ravi owe me?", "Ravi ka udhaar
  kitna hai?", "Ravi ki balance entha undi?"), "history" ("Show Ravi's transaction history",
  "Ravi ne kitna udhaar liya?", "Ravi transactions chupinchu") or "summary" for today ("How much
  did I sell today?", "Aaj kitni collection hui?", "Ivala sales entha?"). A message with a money
  amount is never a question: "Ramesh 500 udhaar" stays a sale.
- AliasRequest: "we call him Ravi anna", "Ravi Teja ko Ravi bhi kehte hain", "రవి అని పిలుస్తాం",
  "remember Ravi as Ravi Teja", or "remember this spelling" (after a suggestion tap).
- RegisterRequest: "Add a new customer named Suresh Reddy", "naya grahak Suresh Reddy jodo",
  "కొత్త కస్టమర్ సురేష్ రెడ్డి".
- Stock questions (Round 3 Module 1), also QueryRequest: "stock" for one product ("How many
  Maggi packets are left?", "Maggi kitne bache hain?", "మ్యాగీ ఎన్ని మిగిలాయి?") or for every
  product ("Show stock"), and "low_stock" ("Which products are running low?", "kaun sa saman kam
  hai?", "ఏ సరుకులు తక్కువగా ఉన్నాయి?"). The product words are only words from the message; the
  dialogue matches them exactly against product names and confirmed aliases.
- Shop-specific Memory (Day 2), only in messages without an amount: ProductAliasRequest ("noodles
  means Maggi", "noodles matlab Maggi", "నూడుల్స్ అంటే Maggi") and MemoryRequest, kind "list" ("What
  do you remember?", "याद किए नाम दिखाओ", "గుర్తుంచుకున్న పేర్లు చూపించు") or "forget" ("forget
  noodles", "noodles भूल जाओ", "నూడుల్స్ మర్చిపో"). The Round 2 phrasings "remember X as Y" and "Y is
  also called X" stay AliasRequest; the dialogue may use them for a product when no customer matches.

These only describe what was said. The dialogue decides, asks, and saves nothing without an
explicit confirmation.
"""

from dataclasses import dataclass, field
from typing import Literal

from app.modules.assistant.nlu import brain
from app.modules.assistant.nlu import lexicon as lx
from app.modules.assistant.nlu.numbers import _UNITS as UNIT_WORDS
from app.modules.assistant.nlu.numbers import NUMBER_WORDS
from app.modules.assistant.nlu.rules import (
    _KNOWN,
    Parsed,
    _match_phrases,
    capitalize,
    is_name_word,
    parse,
    strip_name_suffix,
)
from app.modules.assistant.nlu.tokens import BOUNDARY_PUNCTUATION, Token

QueryKind = Literal["balance", "history", "summary", "stock", "low_stock", "brain", "earnings", "sold_by"]
STOCK_QUERIES = ("stock", "low_stock")


@dataclass(frozen=True)
class QueryRequest:
    kind: QueryKind
    names: list[str] = field(default_factory=list)  # the customer's name as written (0-2 words)
    mobile: str | None = None
    # Stock questions: the words that may name the product, as written (empty = every product).
    product_words: list[str] = field(default_factory=list)
    # Business Brain questions (Day 2, Phase 3; nlu/brain.py): the topic and "today" / "week"
    # (None: no period applies, or the one asked is not supported).
    topic: str | None = None
    period: str | None = None


@dataclass(frozen=True)
class AliasRequest:
    alias: list[str] = field(default_factory=list)  # the spoken spelling, honorifics removed
    names: list[str] = field(default_factory=list)  # the customer it belongs to; empty = from context
    this_spelling: bool = False  # "remember this spelling": the spelling typed before a suggestion tap


@dataclass(frozen=True)
class RegisterRequest:
    names: list[str] = field(default_factory=list)
    mobile: str | None = None


@dataclass(frozen=True)
class ProductAliasRequest:
    """"<alias> means <product>". The dialogue matches the product exactly; if only the alias side
    names a product, the two sides are read the other way round. Nothing is saved without a yes."""

    alias: str  # the new name as written
    product_words: list[str] = field(default_factory=list)  # the words naming the existing product


@dataclass(frozen=True)
class MemoryRequest:
    kind: Literal["list", "forget"]
    words: list[str] = field(default_factory=list)  # forget: the alias as written


Request = QueryRequest | AliasRequest | RegisterRequest | ProductAliasRequest | MemoryRequest


def _display(raw: str, token: Token) -> str:
    """The word as typed (tokens are lower-cased), with an English possessive removed."""
    text = raw[token.start : token.end]
    if text.lower().endswith("'s"):
        text = text[:-2]
    return capitalize(text)


def _name_stem(token: Token) -> str | None:
    """The name in this token, if it is one: "Ravi's" → "ravi", "రవికి" → "రవి"."""
    if not token.is_word:
        return None
    text = token.text[:-2] if token.text.endswith("'s") else token.text
    if text in _KNOWN:  # "బాకీ" is a word, not "బా" + the suffix "కీ"
        return None
    return strip_name_suffix(text) or (text if is_name_word(text) else None)


def name_run(raw: str, tokens: list[Token], start: int = 0, stop: int | None = None) -> list[str]:
    """The first run of up to two name words in tokens[start:stop], as typed."""
    names: list[str] = []
    end = len(tokens) if stop is None else stop
    for i in range(start, end):
        token = tokens[i]
        stem = _name_stem(token)
        if stem is not None:
            typed = _display(raw, token)
            if stem != token.text.removesuffix("'s"):  # a Telugu suffix was removed
                typed = capitalize(stem)
            names.append(typed)
            if len(names) == 2 or token.text.endswith("'s"):
                break
        elif names:
            break
    return names


# Connecting words around a surname answer: "The surname is Customer", "उपनाम कस्टमर है".
_SURNAME_FILLER = lx.QUERY_FILLER | lx.SURNAME_WORDS | {
    "it", "its", "it's", "was", "his", "her", "their", "name", "naam", "नाम", "పేరు", "peru"}
# Words that mean the reply is something else (a question, an amount, a payment, yes / no).
_NOT_A_SURNAME = (
    lx.SALE_WORDS | lx.REPAYMENT_WORDS | lx.PAY_WORDS | lx.QUERY_WORDS | lx.QUESTION_WORDS
    | lx.BALANCE_WORDS | lx.HISTORY_WORDS | lx.SUMMARY_WORDS | lx.TODAY_WORDS | lx.YES | lx.NO
    | lx.CANCEL | lx.HONORIFICS | lx.GREETING_WORDS | lx.REGISTER_WORDS | lx.NEW_WORDS
    | lx.ZERO_WORDS | lx.ALL_WORDS
)


def surname_answer(parsed: Parsed, start: int = 0) -> list[str]:
    """The surname in a short reply to "What is X's surname?" (tokens from `start`, for
    example after the word "surname"), when name_run found none because the word is also app
    vocabulary ("Customer", "कस्टमर"). Only for that question: a reply with an amount, a phone
    number, a payment word, a question or yes / no is not a surname, and neither is one with
    more than two words left. Returns [] if unsure."""
    if parsed.request is not None or parsed.money or parsed.phone or parsed.modes or parsed.upi or parsed.cash_said:
        return []
    words = [t for t in parsed.tokens[start:] if t.is_word and t.text not in _SURNAME_FILLER]
    if not 1 <= len(words) <= 2:
        return []
    if any(t.text in _NOT_A_SURNAME or len(t.text) < 2 or not t.text[0].isalpha() for t in words):
        return []
    return [_display(parsed.raw, t) for t in words]


def _alias_words(raw: str, tokens: list[Token], start: int, stop: int) -> list[str]:
    """Name words in tokens[start:stop], skipping honorifics ("Ravi anna" → ["Ravi"])."""
    words: list[str] = []
    for i in range(start, stop):
        token = tokens[i]
        if token.text in lx.HONORIFICS:
            continue
        if token.is_word and is_name_word(token.text):
            words.append(_display(raw, token))
            if len(words) == 2:
                break
        elif words:  # a known word or punctuation ends the alias
            break
    return words


def _alias_request(p: Parsed, words: set[str]) -> AliasRequest | None:
    tokens, raw = p.tokens, p.raw
    # "remember Ravi as Ravi Teja" / "remember this spelling"
    if words & lx.REMEMBER_WORDS:
        idx = next(i for i, t in enumerate(tokens) if t.text in lx.REMEMBER_WORDS)
        as_idx = next((i for i, t in enumerate(tokens) if t.text == "as" and i > idx), None)
        if as_idx is not None:
            alias = _alias_words(raw, tokens, idx + 1, as_idx)
            names = name_run(raw, tokens, as_idx + 1)
            if alias:
                return AliasRequest(alias=alias, names=names)
        if words & lx.SPELLING_WORDS or not name_run(raw, tokens):
            return AliasRequest(this_spelling=True)
    # English: "we call him Ravi anna", "Ravi Teja is also called Ravi"
    for start, end, _ in _match_phrases(tokens, lx.ALIAS_BEFORE, set()):
        alias = _alias_words(raw, tokens, end, len(tokens))
        if alias:
            return AliasRequest(alias=alias, names=name_run(raw, tokens, 0, start))
    # Hindi / Telugu: "Ravi bhaiya bhi kehte hain", "Ravi Teja ko Ravi bhi kehte hain", "రవి అని పిలుస్తాం"
    for start, _end, _ in _match_phrases(tokens, lx.ALIAS_AFTER, set()):
        # The alias is the name run just before the phrase; the customer, if named, comes earlier.
        j = start - 1
        while j >= 0 and tokens[j].text in lx.HONORIFICS:
            j -= 1
        alias_end = j + 1
        while j >= 0 and _name_stem(tokens[j]) is not None and alias_end - j <= 2:
            j -= 1
        alias = _alias_words(raw, tokens, j + 1, alias_end)
        if alias:
            return AliasRequest(alias=alias, names=name_run(raw, tokens, 0, j + 1))
    return None


def _is_registration(words: set[str]) -> bool:
    if words & lx.NEW_WORDS and words & lx.CUSTOMER_WORDS:
        return True
    if "register" in words or "namodu" in words or "నమోదు" in words:
        return True
    return bool(words & lx.REGISTER_WORDS and words & lx.CUSTOMER_WORDS)


def _person_question(p: Parsed, words: set[str]) -> QueryRequest | None:
    """UTC-02: a sales or earnings question that names a person is about that person, never the
    shop's figures. The customer is looked up by exact match, as for every question.

    - "How much did I sell to Ramesh?": what the shop sold to Ramesh, his entries ("history").
    - "How much did Ramesh sell?": the shop keeps only its own sales ("sold_by").
    - "How much does Srinivas earn?": the shop keeps no record of earnings ("earnings").
    The replies for the last two say what can be asked instead.
    """
    asked = bool(words & lx.QUESTION_WORDS) or p.raw.rstrip().endswith("?")
    if not asked or words & (lx.BALANCE_WORDS | lx.HISTORY_WORDS):
        return None  # the balance and history questions keep their own rules
    if words & brain.SELL_VERBS:
        to = next((i for i, t in enumerate(p.tokens) if t.text == "to"), None)
        if to is not None:
            buyer = brain.person_names(p, to + 1)
            return QueryRequest(kind="history", names=buyer, mobile=p.phone) if buyer else None
        seller = brain.person_names(p)
        return QueryRequest(kind="sold_by", names=seller, mobile=p.phone) if seller else None
    if words & brain.EARN_WORDS:
        earner = brain.person_names(p)
        return QueryRequest(kind="earnings", names=earner, mobile=p.phone) if earner else None
    return None


def _query_kind(p: Parsed, words: set[str], names: list[str]) -> QueryKind | None:
    asked = bool(words & lx.QUESTION_WORDS) or p.raw.rstrip().endswith("?")
    if words & lx.HISTORY_WORDS:
        return "history"
    if asked and words & lx.BALANCE_WORDS and words & lx.TOOK_WORDS:
        return "history"  # "Ravi ne kitna udhaar liya?": what he took, entry by entry
    if asked and words & lx.BALANCE_WORDS:
        return "balance"
    if words & lx.SUMMARY_WORDS and not names:
        return "summary"
    if not names and words & lx.SALES_TOPIC_WORDS and (asked or words & lx.TODAY_WORDS):
        return "summary"
    if not names and asked and words & lx.TODAY_WORDS:
        return "summary"
    return None


# Words that make a message about customers, money or today's sales, never about stock.
_NOT_STOCK = (
    lx.BALANCE_WORDS | lx.HISTORY_WORDS | lx.SUMMARY_WORDS | lx.SALES_TOPIC_WORDS | lx.TODAY_WORDS
    | lx.CUSTOMER_WORDS | lx.REGISTER_WORDS | lx.PAY_WORDS | lx.REPAYMENT_WORDS | lx.ZERO_WORDS
    | lx.YES | lx.NO | lx.CANCEL
)
# Words in a stock question that never name a product.
_NOT_PRODUCT = (
    (_KNOWN - lx.GROCERY_WORDS) | lx.STOCK_FILLER | lx.STOCK_WORDS | lx.LOW_WORDS | lx.PRODUCT_WORDS
    | UNIT_WORDS
)


def _stock_request(p: Parsed, words: set[str]) -> QueryRequest | None:
    if words & _NOT_STOCK:
        return None
    low = bool(words & lx.LOW_WORDS) or ("out" in words and bool(words & {"stock", "running"}))
    if not low and not words & lx.STOCK_WORDS:
        return None
    product: list[str] = []
    last = -1  # token index of the last product word
    tokens = p.tokens
    for i, t in enumerate(tokens):
        if t.is_word and last == i - 2 and tokens[i - 1].text == "-":
            product[-1] = f"{product[-1]}-{p.raw[t.start : t.end]}"  # "Parle-G" stays one name
            last = i
        elif t.is_word and t.text not in _NOT_PRODUCT and not t.text[0].isdigit() and len(t.text) >= 2:
            product.append(_display(p.raw, t))
            last = i
    if product:
        return QueryRequest(kind="stock", product_words=product)
    return QueryRequest(kind="low_stock" if low else "stock")


# --- Day 2: Shop-specific Memory ----------------------------------------------------------------

MAX_MEMORY_WORDS = 4  # an alias or a product name; a longer run is a sentence, not a name


def _span(p: Parsed, start: int, stop: int) -> list[str]:
    """The words in tokens[start:stop] as typed, without filler; "Parle-G" stays one word."""
    out: list[str] = []
    last = -2
    for i in range(start, stop):
        t = p.tokens[i]
        if t.is_word and out and last == i - 2 and p.tokens[i - 1].text == "-":
            out[-1] = f"{out[-1]}-{p.raw[t.start : t.end]}"
            last = i
        elif (t.is_word or t.is_number) and t.text not in lx.MEMORY_FILLER:
            out.append(_display(p.raw, t))
            last = i
    return out


def _memory_request(p: Parsed, words: set[str]) -> ProductAliasRequest | MemoryRequest | None:
    tokens = p.tokens
    if words & lx.MEMORY_WORDS and words & lx.MEMORY_SHOW_WORDS:
        return MemoryRequest(kind="list")
    forget = next((i for i, t in enumerate(tokens) if t.text in lx.FORGET_BEFORE), None)
    if forget is not None:
        alias = _span(p, forget + 1, len(tokens))
        return MemoryRequest(kind="forget", words=alias) if 0 < len(alias) <= MAX_MEMORY_WORDS else None
    for start, _end, _ in _match_phrases(tokens, lx.FORGET_AFTER, set()):
        alias = _span(p, 0, start)
        return MemoryRequest(kind="forget", words=alias) if 0 < len(alias) <= MAX_MEMORY_WORDS else None
    means = next((i for i, t in enumerate(tokens) if t.text in lx.MEANS_WORDS), None)
    if means is not None and not p.raw.rstrip().endswith("?") and not words & lx.QUESTION_WORDS:
        alias, product = _span(p, 0, means), _span(p, means + 1, len(tokens))
        if 0 < len(alias) <= MAX_MEMORY_WORDS and 0 < len(product) <= MAX_MEMORY_WORDS:
            return ProductAliasRequest(alias=" ".join(alias), product_words=product)
    return None


# Words a product alias may never contain: the chat would read them as a command or an amount.
_COMMAND_WORDS = (
    lx.YES | lx.NO | lx.CANCEL | lx.SALE_WORDS | lx.REPAYMENT_WORDS | lx.PAY_WORDS | lx.ZERO_WORDS
    | lx.ALL_WORDS | lx.MEANS_WORDS | lx.MEMORY_WORDS | lx.FORGET_BEFORE | NUMBER_WORDS
    | {"cash", "upi", "udhaar", "udhar", "credit", "nagadu", "naqad"}
)


def is_command_alias(text: str) -> bool:
    """Would the chat read this alias as yes / no / cancel, a payment method, an amount or a
    number? Such a word can never become a product's name."""
    p = parse(text)
    if p.mentions or p.modes or p.upi or p.cash_said:
        return True
    return any(t.is_number or t.text in _COMMAND_WORDS for t in p.tokens)


def detect(p: Parsed) -> Request | None:
    words = set(p.words)
    if not p.money:
        remembered = _memory_request(p, words)
        if remembered is not None:
            return remembered
    alias = _alias_request(p, words)
    if alias is not None:
        return alias
    if p.money:
        return None  # an amount means a sale or a payment, never a question or a record
    if _is_registration(words):
        return RegisterRequest(names=name_run(p.raw, p.tokens), mobile=p.phone)
    stock = _stock_request(p, words)
    if stock is not None:
        return stock
    person = _person_question(p, words)
    if person is not None:
        return person
    names = name_run(p.raw, p.tokens)
    kind = _query_kind(p, words, names)
    if kind is not None:
        return QueryRequest(kind=kind, names=names if kind != "summary" else [], mobile=p.phone)
    return None


_RESTOCK_WORDS = frozenset({"restock", "reorder", "re-order", "order", "refill"})
# "What did Ramesh buy?": only a plain "what", or a question mark, turns a sale word into a question.
_WHAT_WORDS = frozenset({"what", "क्या", "kya", "ఏమి", "ఏం", "emi"})


def understand(text: str) -> Parsed:
    """parse() plus the 2C request. A question becomes intent "query" even if it uses a sale
    word ("How much did I sell today?")."""
    parsed = parse(text)
    question = brain.detect(parsed)  # Day 2, Phase 3: whole-shop questions, never with an amount
    if question is not None:
        if question.topic == "sales" and question.period == "today":
            parsed.request = QueryRequest(kind="summary")  # the Round 2 daily summary answers
        else:
            parsed.request = QueryRequest(kind="brain", topic=question.topic, period=question.period)
        parsed.intent = "query"
        return parsed
    words = set(parsed.words)
    asked = parsed.raw.rstrip().endswith("?") or bool(words & lx.QUESTION_WORDS)
    if parsed.intent == "purchase" and not parsed.money and asked and words & _RESTOCK_WORDS:
        # "What should I restock?" asks about stock; it never starts a purchase (nothing was bought).
        parsed.request = QueryRequest(kind="low_stock")
        parsed.intent = "query"
        return parsed
    if parsed.intent in ("purchase", "expense", "ambiguous"):
        return parsed  # Round 3 Module 2: explicit purchase or expense language is never a question
    parsed.request = detect(parsed)
    if (
        parsed.request is None and parsed.intent == "sale" and not parsed.money
        and (parsed.raw.rstrip().endswith("?") or words & _WHAT_WORDS)
        and parsed.first_name is not None and not parsed.walk_in
    ):
        # "What did Ramesh buy?": a question with a customer's name and no amount asks for that
        # customer's entries. Without the question it stays a sale ("Ramesh bought goods").
        names = [n for n in (parsed.first_name, parsed.last_name) if n]
        parsed.request = QueryRequest(kind="history", names=names)
    if isinstance(parsed.request, QueryRequest):
        parsed.intent = "query"
    elif parsed.request is not None:
        parsed.intent = "unknown"
    return parsed
