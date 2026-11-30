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

These only describe what was said. The dialogue decides, asks, and saves nothing without an
explicit confirmation.
"""

from dataclasses import dataclass, field
from typing import Literal

from app.modules.assistant.nlu import lexicon as lx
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

QueryKind = Literal["balance", "history", "summary"]


@dataclass(frozen=True)
class QueryRequest:
    kind: QueryKind
    names: list[str] = field(default_factory=list)  # the customer's name as written (0-2 words)
    mobile: str | None = None


@dataclass(frozen=True)
class AliasRequest:
    alias: list[str] = field(default_factory=list)  # the spoken spelling, honorifics removed
    names: list[str] = field(default_factory=list)  # the customer it belongs to; empty = from context
    this_spelling: bool = False  # "remember this spelling": the spelling typed before a suggestion tap


@dataclass(frozen=True)
class RegisterRequest:
    names: list[str] = field(default_factory=list)
    mobile: str | None = None


Request = QueryRequest | AliasRequest | RegisterRequest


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


def detect(p: Parsed) -> Request | None:
    words = set(p.words)
    alias = _alias_request(p, words)
    if alias is not None:
        return alias
    if p.money:
        return None  # an amount means a sale or a payment, never a question or a record
    if _is_registration(words):
        return RegisterRequest(names=name_run(p.raw, p.tokens), mobile=p.phone)
    names = name_run(p.raw, p.tokens)
    kind = _query_kind(p, words, names)
    if kind is not None:
        return QueryRequest(kind=kind, names=names if kind != "summary" else [], mobile=p.phone)
    return None


def understand(text: str) -> Parsed:
    """parse() plus the 2C request. A question becomes intent "query" even if it uses a sale
    word ("How much did I sell today?")."""
    parsed = parse(text)
    parsed.request = detect(parsed)
    if isinstance(parsed.request, QueryRequest):
        parsed.intent = "query"
    elif parsed.request is not None:
        parsed.intent = "unknown"
    return parsed
