"""Product names, SKUs and matching keys.

Matching is exact on a normalized key: case, Unicode form, spacing and punctuation are
ignored ("Parle-G" and "parle g" are the same key). Different scripts are different keys
("Maggi" and "మ్యాగీ"); they meet only through a confirmed alias. Phonetic or
transliteration similarity produces suggestions, never a match.
"""

import re
import unicodedata

from app.core.errors import DomainError

NAME_MAX_LENGTH = 80
_NAME_EXTRA_CHARS = frozenset(" .'-&/()+%,")
_SKU = re.compile(r"^[A-Z0-9][A-Z0-9._/-]{0,31}$")


def product_key(value: str) -> str:
    """NFKC, case-folded, punctuation replaced by spaces, whitespace collapsed."""
    text = unicodedata.normalize("NFKC", value).casefold()
    text = "".join(" " if unicodedata.category(ch).startswith("P") else ch for ch in text)
    return " ".join(text.split())


def validate_product_name(value: str, field: str = "name") -> str:
    name = " ".join(unicodedata.normalize("NFC", value).split())
    if not name or not product_key(name):
        raise DomainError("PRODUCT_NAME_REQUIRED", f"{field} is required.", details={"field": field})
    if len(name) > NAME_MAX_LENGTH:
        raise DomainError(
            "PRODUCT_NAME_TOO_LONG",
            f"{field} must be at most {NAME_MAX_LENGTH} characters.",
            details={"field": field},
        )
    for ch in name:
        if ch in _NAME_EXTRA_CHARS or unicodedata.category(ch)[0] in ("L", "M", "N"):
            continue
        raise DomainError(
            "PRODUCT_NAME_INVALID_CHARACTERS",
            f"{field} may only contain letters, digits, spaces and . ' - & / ( ) + % ,",
            details={"field": field},
        )
    return name


def normalize_sku(value: str | None) -> str | None:
    if value is None or not value.strip():
        return None
    sku = value.strip().upper()
    if not _SKU.match(sku):
        raise DomainError(
            "INVALID_SKU",
            "A SKU has up to 32 letters, digits, dots, dashes, slashes or underscores.",
        )
    return sku


def clean_category(value: str | None) -> str | None:
    if value is None:
        return None
    text = " ".join(value.split())
    return text or None
