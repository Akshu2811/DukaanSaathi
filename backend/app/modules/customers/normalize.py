"""Normalization for exact customer matching.

These functions make matching insensitive to case, spacing, punctuation, Unicode form,
and the way a phone number is written. They do NOT transliterate or do phonetic
matching: "Ramesh" and "रमेश" are different keys. Cross-script matching works only
through verified aliases. Transliteration and phonetic keys (transliterate.py) produce
suggestions, never a selection.
"""

import re
import unicodedata

from app.core.errors import DomainError
from app.modules.customers.transliterate import detect_script, is_latin, propose_latin

NAME_MAX_LENGTH = 50
_NAME_EXTRA_CHARS = frozenset(" .'-")


def clean_display_name(value: str) -> str:
    """The name as stored for display: NFC-normalized with single spaces."""
    return " ".join(unicodedata.normalize("NFC", value).split())


def normalize_name_key(value: str) -> str:
    """Matching key: NFKC, case-folded, punctuation removed, whitespace collapsed."""
    text = unicodedata.normalize("NFKC", value).casefold()
    text = "".join(ch for ch in text if not unicodedata.category(ch).startswith("P"))
    return " ".join(text.split())


def validate_name(value: str, field: str) -> str:
    """Return the display name, or raise if it's empty or has characters a name can't contain."""
    name = clean_display_name(value)
    if not name or not normalize_name_key(name):
        raise DomainError("NAME_REQUIRED", f"{field} is required.", details={"field": field})
    if len(name) > NAME_MAX_LENGTH:
        raise DomainError(
            "NAME_TOO_LONG",
            f"{field} must be at most {NAME_MAX_LENGTH} characters.",
            details={"field": field},
        )
    for ch in name:
        if ch in _NAME_EXTRA_CHARS or unicodedata.category(ch)[0] in ("L", "M"):
            continue
        raise DomainError(
            "NAME_INVALID_CHARACTERS",
            f"{field} may only contain letters, spaces, dots, apostrophes and hyphens.",
            details={"field": field},
        )
    return name


def validate_canonical_name(value: str, field: str) -> str:
    """A canonical name must also be in Latin script. Otherwise return a proposal to confirm."""
    name = validate_name(value, field)
    if not is_latin(name):
        raise DomainError(
            "CANONICAL_NAME_NOT_LATIN",
            f"{field} must be saved in English (Latin) letters. Confirm the proposed spelling.",
            details={"field": field, "script": detect_script(name), "proposal": propose_latin(name)},
        )
    return name


_MOBILE_SEPARATORS = re.compile(r"[\s\-().]")
_INDIAN_MOBILE = re.compile(r"^[6-9]\d{9}$")


def normalize_mobile(value: str) -> str:
    """Return the 10-digit Indian mobile number, or raise INVALID_MOBILE.

    Accepts spacing, dashes, a +91 / 91 / 0 prefix, and Devanagari or Telugu digits.
    """
    text = _MOBILE_SEPARATORS.sub("", unicodedata.normalize("NFKC", value))
    if text.startswith("+"):
        text = text[1:]
    if not text or not all(ch.isdigit() for ch in text):
        raise DomainError("INVALID_MOBILE", "Mobile number must contain only digits.")
    digits = "".join(str(unicodedata.digit(ch)) for ch in text)
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if not _INDIAN_MOBILE.match(digits):
        raise DomainError(
            "INVALID_MOBILE", "Mobile number must be a 10-digit Indian mobile number."
        )
    return digits
