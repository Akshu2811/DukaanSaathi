"""Which language should the assistant reply in?

Decision for each message, in order:
1. A manual choice in the app (language_override) always wins.
2. Telugu or Devanagari script decides directly (te / hi).
3. Latin text: romanized Hindi and Telugu words are counted against English words. The
   language changes only when one clearly wins and the message has at least 3 words (or the
   message has an English word and no Hindi or Telugu word at all).
4. Otherwise (short replies such as "500", "ok", a name) the conversation keeps its language.
"""

from dataclasses import dataclass
from typing import Literal

from app.modules.assistant.nlu import lexicon as lx
from app.modules.assistant.nlu.tokens import normalize_text, tokenize
from app.modules.customers.transliterate import detect_script

Language = Literal["en", "hi", "te"]
SUPPORTED: tuple[Language, ...] = ("en", "hi", "te")
MIN_WORDS = 3
# Everyday English words that are not sale or payment words. They never outvote a Hindi or
# Telugu word: they only tell plain English apart from a name or a number.
_ENGLISH_COMMON = frozenset({
    "what", "which", "who", "how", "when", "where", "why", "is", "are", "was", "were", "do", "does", "did",
    "the", "my", "me", "this", "that", "any", "of", "and", "in", "for", "to", "have", "has", "can", "will",
    "much", "many", "show", "tell", "give", "please", "running", "low", "left", "there",
})  # fmt: skip


@dataclass(frozen=True)
class Detection:
    language: Language | None  # None: not confident
    reason: str


def detect(text: str) -> Detection:
    raw = normalize_text(text)
    script = detect_script(raw)
    if script == "telugu":
        return Detection("te", "script")
    if script == "devanagari":
        return Detection("hi", "script")
    if script == "mixed":
        # Indic script mixed with Latin (for example an English name in a Telugu sentence).
        telugu = any("ఀ" <= ch <= "౿" for ch in raw)
        devanagari = any("ऀ" <= ch <= "ॿ" for ch in raw)
        if telugu != devanagari:
            return Detection("te" if telugu else "hi", "script")
        return Detection(None, "mixed scripts")

    words = [t.text for t in tokenize(raw) if t.is_word]
    if len(words) < MIN_WORDS:
        return Detection(None, "too short")
    scores = {
        code: sum((w in lex.hints) + 2 * (w in lex.strong_hints) for w in words)
        for code, lex in (("en", lx.EN), ("hi", lx.HI), ("te", lx.TE))
    }
    best = max(scores, key=lambda k: scores[k])
    runner_up = max(v for k, v in scores.items() if k != best)
    if scores[best] >= 2 and scores[best] > runner_up:
        return Detection(best, "romanized words")  # type: ignore[arg-type]
    plain_english = scores["en"] + sum(w in _ENGLISH_COMMON for w in words)
    if scores["hi"] == 0 and scores["te"] == 0 and plain_english >= 2:
        # Plain English with no Hindi or Telugu word at all ("Which products are running low?"):
        # the reply follows it, so a conversation does not stay in Telugu after one Telugu message.
        return Detection("en", "english words only")
    return Detection(None, "unclear")


def decide(text: str, *, current: str, override: str | None) -> Language:
    if override in SUPPORTED:
        return override  # type: ignore[return-value]
    detected = detect(text).language
    if detected is not None:
        return detected
    return current if current in SUPPORTED else "en"  # type: ignore[return-value]
