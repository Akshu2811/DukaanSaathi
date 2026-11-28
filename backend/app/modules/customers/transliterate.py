"""Script detection, Telugu/Devanagari → Latin transliteration proposals, and phonetic keys.

Canonical customer names are stored in Latin script. When a shopkeeper gives a name in
Telugu or Hindi, the backend proposes a Latin spelling with `propose_latin`. The proposal
is ALWAYS shown to the shopkeeper to confirm or edit. Nothing here is used to identify a
customer automatically: phonetic keys only produce suggestions that need an explicit pick.

Telugu (U+0C00–U+0C7F) and Devanagari (U+0900–U+097F) Unicode blocks are laid out in
parallel, so one table indexed by offset within the block serves both.
"""

import unicodedata
from typing import Literal

Script = Literal["latin", "telugu", "devanagari", "mixed", "other"]

_DEVANAGARI = (0x0900, 0x097F)
_TELUGU = (0x0C00, 0x0C7F)

LANGUAGE_FOR_SCRIPT: dict[str, str] = {"latin": "en", "telugu": "te", "devanagari": "hi"}


def _char_script(ch: str) -> str | None:
    code = ord(ch)
    if _DEVANAGARI[0] <= code <= _DEVANAGARI[1]:
        return "devanagari"
    if _TELUGU[0] <= code <= _TELUGU[1]:
        return "telugu"
    if unicodedata.category(ch)[0] == "L" and unicodedata.name(ch, "").startswith("LATIN"):
        return "latin"
    if unicodedata.category(ch)[0] in ("L", "M"):
        return "other"
    return None  # spaces, punctuation


def detect_script(text: str) -> Script:
    scripts = {s for ch in text if (s := _char_script(ch)) is not None}
    if not scripts:
        return "other"
    if len(scripts) > 1:
        return "mixed"
    return scripts.pop()  # type: ignore[return-value]


def is_latin(text: str) -> bool:
    return detect_script(text) == "latin"


# Offsets within the block -> Latin, using common Indian-English name spelling
# (long vowels collapse to the short letter: ā → a, ī → i).
_VOWELS = {
    0x05: "a", 0x06: "a", 0x07: "i", 0x08: "i", 0x09: "u", 0x0A: "u", 0x0B: "ri",
    0x0C: "lu", 0x0E: "e", 0x0F: "e", 0x10: "ai", 0x12: "o", 0x13: "o", 0x14: "au",
}
_CONSONANTS = {
    0x15: "k", 0x16: "kh", 0x17: "g", 0x18: "gh", 0x19: "n",
    0x1A: "ch", 0x1B: "chh", 0x1C: "j", 0x1D: "jh", 0x1E: "n",
    0x1F: "t", 0x20: "th", 0x21: "d", 0x22: "dh", 0x23: "n",
    0x24: "t", 0x25: "th", 0x26: "d", 0x27: "dh", 0x28: "n", 0x29: "n",
    0x2A: "p", 0x2B: "ph", 0x2C: "b", 0x2D: "bh", 0x2E: "m",
    0x2F: "y", 0x30: "r", 0x31: "r", 0x32: "l", 0x33: "l", 0x34: "l", 0x35: "v",
    0x36: "sh", 0x37: "sh", 0x38: "s", 0x39: "h",
}
_MATRAS = {
    0x3E: "a", 0x3F: "i", 0x40: "i", 0x41: "u", 0x42: "u", 0x43: "ri", 0x44: "ri",
    0x46: "e", 0x47: "e", 0x48: "ai", 0x4A: "o", 0x4B: "o", 0x4C: "au",
}
_VIRAMA = 0x4D
_NUKTA = 0x3C
_ANUSVARA, _CANDRABINDU, _VISARGA = 0x02, 0x01, 0x03
# Devanagari precomposed nukta letters (U+0958–U+095F).
_NUKTA_LETTERS = {0x58: "q", 0x59: "kh", 0x5A: "gh", 0x5B: "z", 0x5C: "r", 0x5D: "rh", 0x5E: "f", 0x5F: "y"}
_NUKTA_FORMS = {"k": "q", "kh": "kh", "g": "gh", "j": "z", "d": "r", "dh": "rh", "ph": "f"}
_LABIALS = {"p", "ph", "b", "bh", "m"}


def _offset(ch: str) -> tuple[str, int] | None:
    code = ord(ch)
    for name, (start, end) in (("devanagari", _DEVANAGARI), ("telugu", _TELUGU)):
        if start <= code <= end:
            return name, code - start
    return None


def _transliterate_word(word: str) -> str:
    out: list[str] = []
    pending_schwa = False  # a consonant was emitted and still carries its inherent "a"
    script = None
    chars = list(word)
    for i, ch in enumerate(chars):
        located = _offset(ch)
        if located is None:
            if pending_schwa:
                out.append("a")
                pending_schwa = False
            out.append(ch)
            continue
        script, off = located
        nxt = _offset(chars[i + 1])[1] if i + 1 < len(chars) and _offset(chars[i + 1]) else None

        if off in _CONSONANTS or off in _NUKTA_LETTERS:
            if pending_schwa:
                out.append("a")
            out.append(_CONSONANTS.get(off) or _NUKTA_LETTERS[off])
            pending_schwa = True
        elif off == _NUKTA and out:
            out[-1] = _NUKTA_FORMS.get(out[-1], out[-1])
        elif off in _MATRAS:
            out.append(_MATRAS[off])
            pending_schwa = False
        elif off == _VIRAMA:
            pending_schwa = False
        elif off in _VOWELS:
            if pending_schwa:
                out.append("a")
                pending_schwa = False
            out.append(_VOWELS[off])
        elif off in (_ANUSVARA, _CANDRABINDU):
            if pending_schwa:
                out.append("a")
                pending_schwa = False
            following = _CONSONANTS.get(nxt) if nxt is not None else None
            out.append("m" if following in _LABIALS else "n")
        elif off == _VISARGA:
            if pending_schwa:
                out.append("a")
                pending_schwa = False
            out.append("h")
        # Other signs (length marks, digits, dandas) are dropped.

    # Hindi drops the final inherent vowel (रमेश → Ramesh). Telugu writes it explicitly
    # with a virama when it is silent (రమేష్), so a final inherent "a" is kept (సీత → Sita).
    if pending_schwa and script == "telugu":
        out.append("a")
    text = "".join(out)
    if text.startswith("shr"):  # श्री / శ్రీ → "Sri", the usual English spelling
        text = "s" + text[2:]
    return text


def propose_latin(text: str) -> str:
    """A Latin-script spelling proposal for a Telugu or Devanagari name. Needs confirmation."""
    words = unicodedata.normalize("NFC", text).split()
    return " ".join(_transliterate_word(w).capitalize() for w in words if _transliterate_word(w))


# Phonetic key for SUGGESTIONS ONLY: groups spellings that sound alike
# (Rammesh / Ramesh, Reddi / Reddy, Laxmi / Lakshmi). Never used to select a customer.
_PHONETIC_REPLACEMENTS = [
    ("ksh", "x"), ("aa", "a"), ("ee", "i"), ("ii", "i"), ("oo", "u"), ("uu", "u"),
    ("sh", "s"), ("ph", "f"), ("w", "v"), ("z", "j"), ("q", "k"), ("y", "i"), ("ck", "k"),
]


def phonetic_key(text: str) -> str:
    latin = propose_latin(text) if not is_latin(text) else text
    key = "".join(ch for ch in unicodedata.normalize("NFKD", latin.casefold()) if ch.isalpha())
    for old, new in _PHONETIC_REPLACEMENTS:
        key = key.replace(old, new)
    # Aspirated consonants: kh → k, th → t, dh → d, bh → b, gh → g, ch stays.
    key = "".join(
        ch for i, ch in enumerate(key) if not (ch == "h" and i > 0 and key[i - 1] in "kgtdbp")
    )
    # Collapse doubled letters (Rammesh → Ramesh).
    collapsed = [ch for i, ch in enumerate(key) if i == 0 or ch != key[i - 1]]
    return "".join(collapsed)
