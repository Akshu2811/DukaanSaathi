"""Finds the numbers in a message and decides which of them are amounts of money.

Every amount is converted to integer paise by splitting strings, never via floats.
Numbers that are not money are kept with another kind, so they are never mistaken for
amounts: quantities ("5 kg"), mobile numbers (10+ digits), dates ("12/11") and times.
"""

from dataclasses import dataclass
from typing import Literal

from app.core.money import MAX_AMOUNT_PAISE
from app.modules.assistant.nlu.tokens import Token

Kind = Literal["money", "quantity", "phone", "other"]

_UNITS = frozenset(
    {
        "kg", "kgs", "kilo", "kilos", "g", "gm", "gms", "gram", "grams", "l", "ltr", "ltrs",
        "litre", "litres", "liter", "liters", "ml", "packet", "packets", "pkt", "pkts", "pc",
        "pcs", "piece", "pieces", "dozen", "bag", "bags", "bottle", "bottles", "box", "boxes",
        "units", "unit", "nos", "items", "item",
    }
)  # fmt: skip
_CURRENCY_BEFORE = frozenset({"₹", "rs", "inr"})
_CURRENCY_AFTER = frozenset({"rupees", "rupee", "rs", "₹", "bucks"})

_SMALL = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
    "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13,
    "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18,
    "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
    "seventy": 70, "eighty": 80, "ninety": 90,
}  # fmt: skip
_SCALES = {"hundred": 100, "thousand": 1_000, "lakh": 100_000, "lakhs": 100_000, "lac": 100_000,
           "crore": 10_000_000}  # fmt: skip
NUMBER_WORDS = frozenset(_SMALL) | frozenset(_SCALES)


@dataclass(frozen=True)
class Mention:
    paise: int
    kind: Kind
    start: int  # token index (inclusive)
    end: int  # token index (exclusive)
    text: str  # the original text of the number, with any currency sign


def _digits_to_paise(token: str) -> tuple[int, bool] | None:
    """Return (paise, is_phone_like) for a digit token such as '1,25,000.50' or '2k'."""
    thousands = token.endswith("k")
    body = token[:-1] if thousands else token
    body = body.replace(",", "")
    rupees_text, _, fraction = body.partition(".")
    if not rupees_text.isdigit() or (fraction and (not fraction.isdigit() or len(fraction) > 2)):
        return None
    phone_like = not fraction and not thousands and len(rupees_text) >= 10
    rupees = int(rupees_text) * (1000 if thousands else 1)
    paise = rupees * 100 + (int(fraction.ljust(2, "0")) if fraction else 0)
    if thousands and fraction:
        return None
    return paise, phone_like


def _words_value(words: list[str]) -> int:
    total, current = 0, 0
    for w in words:
        if w in _SMALL:
            current += _SMALL[w]
        elif w == "hundred":
            current = max(current, 1) * 100
        elif w in _SCALES:
            total += max(current, 1) * _SCALES[w]
            current = 0
    return total + current


def _text_of(raw: str, tokens: list[Token], start: int, end: int) -> str:
    return raw[tokens[start].start : tokens[end - 1].end]


def find_numbers(raw: str, tokens: list[Token]) -> list[Mention]:
    mentions: list[Mention] = []
    i = 0
    while i < len(tokens):
        t = tokens[i]
        start, value_paise, phone_like = i, None, False

        if t.is_number:
            parsed = _digits_to_paise(t.text)
            if parsed is None:
                mentions.append(Mention(0, "other", i, i + 1, t.text))
                i += 1
                continue
            value_paise, phone_like = parsed
            end = i + 1
        elif t.text in NUMBER_WORDS or (
            t.text in {"a", "an"} and i + 1 < len(tokens) and tokens[i + 1].text in _SCALES
        ):
            j = i
            words: list[str] = []
            while j < len(tokens) and (
                tokens[j].text in NUMBER_WORDS
                or (tokens[j].text in {"a", "an"} and j + 1 < len(tokens) and tokens[j + 1].text in _SCALES)
                or (tokens[j].text == "and" and words and j + 1 < len(tokens) and tokens[j + 1].text in NUMBER_WORDS)
            ):
                if tokens[j].text in NUMBER_WORDS:
                    words.append(tokens[j].text)
                j += 1
            value_paise = _words_value(words) * 100
            end = j
        else:
            i += 1
            continue

        kind: Kind = "phone" if phone_like else "money"
        # Currency sign before: "₹500", "rs 500", "rs. 500".
        if start > 0 and tokens[start - 1].text in _CURRENCY_BEFORE:
            start -= 1
        elif start > 1 and tokens[start - 1].text == "." and tokens[start - 2].text == "rs":
            start -= 2
        # What follows decides the kind.
        nxt = tokens[end].text if end < len(tokens) else ""
        after = tokens[end + 1].text if end + 1 < len(tokens) else ""
        before = tokens[i - 1].text if i > 0 else ""
        if nxt in _UNITS:
            kind, end = "quantity", end + 1
        elif nxt in {"am", "pm", "%", "x"} or (nxt == ":" and after[:1].isdigit()):
            kind = "other"
        elif nxt == "/" and after[:1].isdigit():
            kind = "other"  # a date such as 12/11
        elif before in {"/", ":"} and i > 1 and tokens[i - 2].is_number:
            kind = "other"  # the second half of a date or time
        elif nxt == "/" and after == "-":
            end += 2  # "500/-"
        elif nxt in _CURRENCY_AFTER:
            end += 1
        if kind == "money" and value_paise is not None and value_paise > MAX_AMOUNT_PAISE:
            kind = "other"

        mentions.append(Mention(value_paise or 0, kind, start, end, _text_of(raw, tokens, start, end)))
        i = end
    return mentions


def money(mentions: list[Mention]) -> list[Mention]:
    return [m for m in mentions if m.kind == "money"]
