"""Yes / no / cancel replies in English, Hindi and Telugu, decided by fixed word lists. Never by an LLM.

A message is only "yes" when every word in it is a yes-word or harmless filler. Anything
unclear returns None, and the assistant asks again instead of guessing.
"""

from typing import Literal

from app.modules.assistant.nlu import lexicon as lx
from app.modules.assistant.nlu.tokens import normalize_text, tokenize

Decision = Literal["yes", "no", "cancel"]

_VOCABULARY = lx.YES | lx.NO | lx.CANCEL | lx.FILLER


def classify(text: str) -> Decision | None:
    tokens = tokenize(normalize_text(text))
    words = [t.text for t in tokens if t.is_word]
    if not words or any(t.is_number for t in tokens) or len(words) > 6:
        return None
    if any(w not in _VOCABULARY for w in words):
        return None
    has_cancel = any(w in lx.CANCEL for w in words) or ("never" in words and "mind" in words)
    has_no = any(w in lx.NO for w in words)
    # "जी" / "ji" and "ok" are yes-words, but "ना" next to a yes-word is not a yes.
    has_yes = any(w in lx.YES for w in words)
    if has_cancel:
        return "cancel"
    if has_no:
        return None if has_yes else "no"  # "yes no" is unclear
    return "yes" if has_yes else None
