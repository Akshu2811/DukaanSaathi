"""Turn a stored assistant reply into text for Bulbul to speak (milestone 2E-2).

The spoken text is the reply the shopkeeper sees, minus what only makes sense on screen:
- evidence in brackets ("(from "500")", "(your answer: "cash")", "(calculated: ...)" and the
  Hindi / Telugu equivalents) and customer codes such as "(C-0001)" or "#12" are dropped;
- other brackets ("(3 sales)", a date) are kept as a short pause, without the brackets;
- "₹1,25,050.50" becomes "125050 rupees and 50 paise" (or रुपये / పైసలు, ...). The digits are
  kept exactly as the backend wrote them, only without grouping commas: number words are left
  to Bulbul's own normalization (SARVAM_TTS_PREPROCESSING), so no amount is ever re-spelled
  by hand here;
- dates "28/11/2026" become "28 November 2026" (localized month), "%" a localized "percent",
  "→" a localized "to", a minus sign before an amount a localized "minus";
- quotes, bullets, list numbers and other symbols are removed; each line becomes a sentence.

Nothing is invented and no amount is changed. If more than MAX_SPOKEN_CHARS remain, whole
sentences are kept up to the limit (then, for one very long sentence, whole comma-separated
parts), so an amount is never cut in half. A reply with nothing to say (empty, raw JSON,
only symbols) gives None.

Pure functions: no database, no provider, no I/O. Hindi and Telugu wording (month names,
currency words) needs a native speaker's review, like the reply templates.
"""

import json
import re
from dataclasses import dataclass

from app.core.languages import LanguageCode
from app.modules.assistant.locales import en, hi, te

MAX_SPOKEN_CHARS = 600


@dataclass(frozen=True)
class SpokenText:
    text: str
    language: LanguageCode
    truncated: bool


@dataclass(frozen=True)
class _Words:
    rupee: str
    rupees: str
    paisa: str
    paise: str
    and_: str
    to: str
    minus: str
    percent: str
    months: tuple[str, ...]
    stop: str  # sentence end
    calculated: str  # the "calculated:" evidence prefix in this language


WORDS: dict[LanguageCode, _Words] = {
    "en": _Words("rupee", "rupees", "paisa", "paise", "and", "to", "minus", "percent",
                 ("January", "February", "March", "April", "May", "June", "July", "August",
                  "September", "October", "November", "December"), ".", en.calculated("").strip()),
    "hi": _Words("रुपया", "रुपये", "पैसा", "पैसे", "और", "से", "माइनस", "प्रतिशत",
                 ("जनवरी", "फ़रवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई", "अगस्त", "सितंबर",
                  "अक्टूबर", "नवंबर", "दिसंबर"), "।", hi.calculated("").strip()),
    "te": _Words("రూపాయి", "రూపాయలు", "పైసా", "పైసలు", "మరియు", "నుండి", "మైనస్", "శాతం",
                 ("జనవరి", "ఫిబ్రవరి", "మార్చి", "ఏప్రిల్", "మే", "జూన్", "జూలై", "ఆగస్టు",
                  "సెప్టెంబర్", "అక్టోబర్", "నవంబర్", "డిసెంబర్"), ".", te.calculated("").strip()),
}

_EVIDENCE_PREFIXES = tuple(w.calculated for w in WORDS.values())
_PLURAL = re.compile(r"(?<=[^\W\d_])\((?:s|es)\)")  # "reversal(s)" -> "reversal"
_PAREN = re.compile(r"\(([^()]*)\)")
_CODE = re.compile(r"^\s*C-\d+\s*$")
_LOOSE_CODE = re.compile(r"\bC-\d+\b|#\d+")
_BULLET = re.compile(r"^\s*(?:[-•*·▪–]+|\d{1,2}[.)])\s+")
_DATE = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b")
_MONEY = re.compile(
    r"(?P<neg>[−-]\s?)?(?:₹|\bRs\.?\s?|\bINR\s?)\s?(?P<whole>\d{1,3}(?:,\d{2,3})+|\d+)(?:\.(?P<frac>\d{1,2}))?(?!\d)"
)
_GROUPED = re.compile(r"(?<![\d.])\d{1,3}(?:,\d{2,3})+(?![\d,])")
_PERCENT = re.compile(r"(\d+(?:\.\d+)?)\s?%")
_MINUS_NUMBER = re.compile(r"[−](?=\s?\d)")
_SYMBOLS = re.compile(r"[\"“”„«»`*_~|<>{}\[\]\\/#=+^−→⇒·•▪—]")
_SPACES = re.compile(r"\s+")
_COMMA_BEFORE_PUNCT = re.compile(r"\s*,\s*([:.,!?।])")
_SPACE_BEFORE_PUNCT = re.compile(r"\s+([:.,!?।])")
_SENTENCE = re.compile(r"(?<=[.!?।])\s+")
_LETTER = re.compile(r"[^\W\d_]")


def _amount(match: re.Match[str], w: _Words) -> str:
    whole = int(match["whole"].replace(",", ""))
    frac = match["frac"]
    paise = int(frac.ljust(2, "0")) if frac else 0
    parts = []
    if whole or not paise:
        parts.append(f"{whole} {w.rupee if whole == 1 else w.rupees}")
    if paise:
        parts.append(f"{paise} {w.paisa if paise == 1 else w.paise}")
    spoken = f" {w.and_} ".join(parts)
    return f"{w.minus} {spoken}" if match["neg"] else spoken


def _date(match: re.Match[str], w: _Words) -> str:
    day, month, year = int(match[1]), int(match[2]), match[3]
    if not (1 <= month <= 12 and 1 <= day <= 31):
        return f"{match[1]} {match[2]} {year}"
    return f"{day} {w.months[month - 1]} {year}"


def _bracket(match: re.Match[str]) -> str:
    inner = match[1].strip()
    if not inner or _CODE.match(inner) or '"' in inner or "“" in inner or inner.startswith(_EVIDENCE_PREFIXES):
        return ""  # evidence or an internal code: shown on screen, not spoken
    return f", {inner},"


def _line(line: str, w: _Words) -> str:
    line = _PLURAL.sub("", line)
    line = _PAREN.sub(_bracket, line)
    line = _LOOSE_CODE.sub("", line)
    line = _BULLET.sub("", line)
    line = _DATE.sub(lambda m: _date(m, w), line)
    line = _MONEY.sub(lambda m: _amount(m, w), line)
    line = _GROUPED.sub(lambda m: m[0].replace(",", ""), line)
    line = _PERCENT.sub(lambda m: f"{m[1]} {w.percent}", line)
    if not _LETTER.search(_SYMBOLS.sub(" ", line)):
        return ""  # only symbols (an arrow alone must not become the word "to")
    line = line.replace("→", f" {w.to} ").replace("⇒", f" {w.to} ")
    line = _MINUS_NUMBER.sub(f"{w.minus} ", line)
    line = _SYMBOLS.sub(" ", line)
    line = _SPACES.sub(" ", line).strip(" ,")
    line = _COMMA_BEFORE_PUNCT.sub(r"\1", line)
    line = _SPACE_BEFORE_PUNCT.sub(r"\1", line)
    line = _SPACES.sub(" ", line).strip(" ,")
    if not _LETTER.search(line):
        return ""
    if line.endswith(":"):
        line = line[:-1].rstrip()
    if line[-1] not in ".!?।":
        line += w.stop
    return line


def _is_structured(text: str) -> bool:
    stripped = text.strip()
    if not stripped or stripped[0] not in "{[":
        return False
    try:
        json.loads(stripped)
    except ValueError:
        return False
    return True


def _cut(sentence: str, limit: int) -> str:
    """Whole comma-separated parts of one long sentence, up to the limit."""
    kept = ""
    for part in sentence.split(", "):
        candidate = f"{kept}, {part}" if kept else part
        if len(candidate) > limit:
            break
        kept = candidate
    return kept


def prepare(text: str, language: str) -> SpokenText | None:
    """The spoken form of a reply, or None if there is nothing useful to say."""
    lang: LanguageCode = language if language in WORDS else "en"  # type: ignore[assignment]
    w = WORDS[lang]
    if _is_structured(text):
        return None
    sentences: list[str] = []
    seen_lines: set[str] = set()
    for raw_line in text.splitlines():
        line = _line(raw_line, w)
        if not line or line.casefold() in seen_lines:  # a repeated line is said once
            continue
        seen_lines.add(line.casefold())
        sentences.extend(s for s in _SENTENCE.split(line) if s)
    if not sentences:
        return None
    spoken, truncated = "", False
    for sentence in sentences:
        candidate = f"{spoken} {sentence}" if spoken else sentence
        if len(candidate) > MAX_SPOKEN_CHARS:
            truncated = True
            if not spoken:  # one very long sentence: keep its first whole parts
                spoken = _cut(sentence, MAX_SPOKEN_CHARS - 1).rstrip(" ,")
                if spoken and spoken[-1] not in ".!?।":
                    spoken += w.stop
            break
        spoken = candidate
    if not spoken or not _LETTER.search(spoken):
        return None
    return SpokenText(text=spoken, language=lang, truncated=truncated)
