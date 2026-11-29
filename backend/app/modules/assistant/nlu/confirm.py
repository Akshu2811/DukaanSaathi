"""Yes / no / cancel replies, decided by a fixed word list. Never by an LLM.

A message is only "yes" when every word in it is a yes-word or harmless filler. Anything
unclear returns None, and the assistant asks again instead of guessing.
"""

from typing import Literal

from app.modules.assistant.nlu.tokens import normalize_text, tokenize

Decision = Literal["yes", "no", "cancel"]

_YES = frozenset({"yes", "y", "yeah", "yep", "yup", "ok", "okay", "confirm", "confirmed", "sure",
                  "correct", "right", "save", "done", "fine"})  # fmt: skip
_NO = frozenset({"no", "n", "nope", "nah", "wrong", "dont", "don't", "not"})
_CANCEL = frozenset({"cancel", "stop", "abort", "nevermind", "forget"})
_FILLER = frozenset({"please", "it", "this", "that", "the", "sale", "go", "ahead", "do", "now",
                     "thanks", "thank", "you", "ji", "mind", "never", "is", "its", "it's", "all",
                     "good", "looks", "a", "entry", "about", "just"})  # fmt: skip


def classify(text: str) -> Decision | None:
    tokens = tokenize(normalize_text(text))
    words = [t.text for t in tokens if t.is_word]
    if not words or any(t.is_number for t in tokens) or len(words) > 6:
        return None
    vocabulary = _YES | _NO | _CANCEL | _FILLER
    if any(w not in vocabulary for w in words):
        return None
    has = {
        "cancel": any(w in _CANCEL for w in words) or ("never" in words and "mind" in words),
        "no": any(w in _NO for w in words),
        "yes": any(w in _YES for w in words),
    }
    if has["cancel"]:
        return "cancel"
    if has["no"]:
        return None if has["yes"] else "no"  # "yes no" is unclear
    return "yes" if has["yes"] else None
