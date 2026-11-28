"""Languages supported by DukaanSaathi."""

from dataclasses import dataclass
from typing import Literal

LanguageCode = Literal["te", "hi", "en"]


@dataclass(frozen=True)
class Language:
    code: LanguageCode
    bcp47: str
    english_name: str
    native_name: str


SUPPORTED_LANGUAGES: tuple[Language, ...] = (
    Language("te", "te-IN", "Telugu", "తెలుగు"),
    Language("hi", "hi-IN", "Hindi", "हिन्दी"),
    Language("en", "en-IN", "English", "English"),
)
