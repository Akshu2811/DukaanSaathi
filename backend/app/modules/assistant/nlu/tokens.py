"""Tokenizer shared by the parser, the amount reader and the role assigner.

Words may be Latin, Devanagari or Telugu. Python's \\w does not treat Indic vowel signs and
viramas as word characters, so the word pattern lists those blocks explicitly; otherwise
"రమేష్" would split into pieces.
"""

import re
import unicodedata
from dataclasses import dataclass

# Devanagari and Telugu digits become ASCII digits (one character each, so offsets stay valid).
_DIGITS = {ord(c): str(i) for i, c in enumerate("०१२३४५६७८९")} | {
    ord(c): str(i) for i, c in enumerate("౦౧౨౩౪౫౬౭౮౯")
}

# Letters plus the Devanagari and Telugu blocks (vowel signs, virama, nukta…), excluding
# their digits (already converted) and the danda punctuation marks.
_WORD_CHAR = r"(?:[^\W\d_]|[ऀ-ॣ॰-ॿఀ-౥౰-౿])"
_TOKEN = re.compile(
    # A comma is part of a number only when digits follow it ("1,25,000"), so "500, paid" keeps
    # its clause boundary.
    rf"₹|\d+(?:,\d+)*(?:\.\d+)?k?|{_WORD_CHAR}+(?:'{_WORD_CHAR}+)?|\S",
    re.UNICODE,
)

BOUNDARY_PUNCTUATION = frozenset({",", ".", ";", "!", "?", "|", "।", "॥"})
BOUNDARY_WORDS = frozenset({"and", "but", "then", "also", "और", "aur", "मगर", "लेकिन", "మరియు", "ఇంకా"})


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
        return bool(re.match(_WORD_CHAR, self.text[0]))


def normalize_text(text: str) -> str:
    # NFC so nukta letters compare equal; ZWNJ marks a join between a word and its suffix in
    # Telugu ("రమేష్‌కి"), so it becomes a space; ZWJ only affects rendering.
    text = unicodedata.normalize("NFC", text).replace("‌", " ").replace("‍", "")
    return " ".join(text.translate(_DIGITS).split())


def tokenize(text: str) -> list[Token]:
    return [Token(m.group().lower(), m.start(), m.end()) for m in _TOKEN.finditer(text)]


def is_boundary(tokens: list[Token], i: int) -> bool:
    """Clause boundary: punctuation or a joining word. "rs." / "रु." are not boundaries."""
    t = tokens[i].text
    if t == "." and i > 0 and tokens[i - 1].text in {"rs", "रु", "रू", "రూ"}:
        return False
    return t in BOUNDARY_PUNCTUATION or t in BOUNDARY_WORDS
