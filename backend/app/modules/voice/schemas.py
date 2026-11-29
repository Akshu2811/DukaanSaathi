from pydantic import BaseModel, Field

from app.core.languages import LanguageCode


class TranscriptionOut(BaseModel):
    """What the shopkeeper said, for review. Nothing is saved, and the assistant is not
    called: the app shows this text in the message box, to edit and send as usual."""

    text: str
    # te / hi / en; null if Sarvam detected another language or reported none.
    language: LanguageCode | None
    # Sarvam's confidence in the detected LANGUAGE (0 to 1), when it detected one. Not a
    # confidence in the words.
    language_probability: float | None = Field(default=None, ge=0, le=1)
