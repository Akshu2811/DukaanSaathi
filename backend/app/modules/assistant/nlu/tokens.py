"""Tokenizer shared by the parser, the amount reader and the role assigner."""

import re
from dataclasses import dataclass

# Devanagari and Telugu digits become ASCII digits (one character each, so offsets stay valid).
_DIGITS = {ord(c): str(i) for i, c in enumerate("०१२३४५६७८९")} | {
    ord(c): str(i) for i, c in enumerate("౦౧౨౩౪౫౬౭౮౯")
}

# A comma is part of a number only when digits follow it ("1,25,000"), so "500, paid" keeps
# its clause boundary.
_TOKEN = re.compile(r"₹|\d+(?:,\d+)*(?:\.\d+)?k?|[^\W\d_]+(?:'[^\W\d_]+)?|\S", re.UNICODE)

BOUNDARY_PUNCTUATION = frozenset({",", ".", ";", "!", "?", "|"})
BOUNDARY_WORDS = frozenset({"and", "but", "then", "also"})


@dataclass(frozen=True)
class Token:
    text: str  # lower-cased
    start: int  # character offsets into the normalized text
    end: int

    @property
    def is_number(self) -> bool:
        return self.text[0].isdigit()

    @property
    def is_word(self) -> bool:
        return self.text[0].isalpha()


def normalize_text(text: str) -> str:
    return " ".join(text.translate(_DIGITS).split())


def tokenize(text: str) -> list[Token]:
    return [Token(m.group().lower(), m.start(), m.end()) for m in _TOKEN.finditer(text)]


def is_boundary(tokens: list[Token], i: int) -> bool:
    """Clause boundary: punctuation or a joining word. "rs." is not a boundary."""
    t = tokens[i].text
    if t == "." and i > 0 and tokens[i - 1].text == "rs":
        return False
    return t in BOUNDARY_PUNCTUATION or t in BOUNDARY_WORDS
