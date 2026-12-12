from pydantic import BaseModel, ConfigDict, Field

from app.core.languages import LanguageCode
from app.core.limits import StrictDbId


class SpeechIn(BaseModel):
    """Which stored assistant reply to speak. Text from the browser is never accepted: the
    spoken text is always built on the backend from the stored reply."""

    model_config = ConfigDict(extra="forbid")

    turn_id: StrictDbId = Field(gt=0)


class TranscriptionOut(BaseModel):
    """What the shopkeeper said, for review. Nothing is saved, and the assistant is not
    called: the app shows this text in the message box, to edit and send as usual."""

    text: str
    # te / hi / en; null if Sarvam detected another language or reported none.
    language: LanguageCode | None
    # Sarvam's confidence in the detected LANGUAGE (0 to 1), when it detected one. Not a
    # confidence in the words.
    language_probability: float | None = Field(default=None, ge=0, le=1)
