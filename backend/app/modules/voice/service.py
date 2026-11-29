"""Speech-to-text for the chat (2E-1): audio in, text out, nothing else.

This module never opens a database session, never calls the assistant and never writes to
the ledger. The audio stays in memory for the request and is then dropped; neither the
audio nor the transcript is logged or stored. The shopkeeper reviews the returned text and
sends it through the normal chat endpoint, where every rule and the explicit confirmation
still apply.
"""

from collections.abc import AsyncIterator

from starlette.requests import ClientDisconnect

from app.core.errors import DomainError
from app.core.languages import LanguageCode
from app.modules.voice import audio
from app.modules.voice.limits import RateLimiter
from app.modules.voice.schemas import TranscriptionOut
from app.providers.base import ProviderUnavailableError, SpeechToTextProvider

# Provider failure reason -> (HTTP status, error code). Everything else is VOICE_UNAVAILABLE.
_PROVIDER_ERRORS = {
    "rejected_audio": (422, "AUDIO_REJECTED"),
}


def _unavailable(reason: str) -> DomainError:
    return DomainError(
        "VOICE_UNAVAILABLE",
        "Speech recognition is not available right now. Type the message instead.",
        details={"reason": reason},
        status_code=503,
    )


async def read_audio(content_type: str | None, content_length: str | None, chunks: AsyncIterator[bytes]) -> tuple[str, bytes]:
    """Check and read an upload: (media type, audio bytes). Reading stops past the limit."""
    media = audio.media_type(content_type)
    if media is None:
        raise DomainError(
            "AUDIO_FORMAT_UNSUPPORTED",
            "This audio format is not supported.",
            details={"allowed": list(audio.ALLOWED_TYPES)},
            status_code=415,
        )
    too_large = DomainError(
        "AUDIO_TOO_LARGE",
        "The recording is too large.",
        details={"max_bytes": audio.MAX_AUDIO_BYTES},
        status_code=413,
    )
    try:
        declared = int(content_length) if content_length is not None else None
    except ValueError:
        declared = None
    if declared is not None and declared > audio.MAX_AUDIO_BYTES:
        raise too_large  # refused before reading the body
    received: list[bytes] = []
    size = 0
    try:
        async for chunk in chunks:
            size += len(chunk)
            if size > audio.MAX_AUDIO_BYTES:
                raise too_large
            received.append(chunk)
    except ClientDisconnect:
        # The connection dropped mid-upload (a phone losing signal): expected, so no error
        # log. The partial audio is dropped, and nothing reaches Sarvam.
        raise DomainError(
            "AUDIO_INCOMPLETE",
            "The recording did not arrive completely. Try again, or type the message.",
            status_code=400,
        ) from None
    data = b"".join(received)
    if len(data) < audio.MIN_AUDIO_BYTES:
        raise DomainError(
            "AUDIO_EMPTY",
            "The recording is empty or too short.",
            details={"min_bytes": audio.MIN_AUDIO_BYTES},
        )
    if not audio.signature_matches(media, data):
        raise DomainError(
            "AUDIO_MALFORMED",
            "The recording does not look like the audio format it claims to be.",
            details={"media_type": media},
        )
    return media, data


async def transcribe(
    provider: SpeechToTextProvider,
    limiter: RateLimiter,
    shop_id: int,
    content_type: str | None,
    content_length: str | None,
    chunks: AsyncIterator[bytes],
    language: LanguageCode | None,
) -> TranscriptionOut:
    if not provider.available:
        raise _unavailable("not_configured")  # before reading any audio
    media, data = await read_audio(content_type, content_length, chunks)
    retry_after = limiter.acquire(shop_id)  # counted only for audio that would reach Sarvam
    if retry_after is not None:
        raise DomainError(
            "VOICE_RATE_LIMITED",
            "Too many recordings in a short time. Wait a moment, or type the message.",
            details={"retry_after_seconds": retry_after},
            status_code=429,
        )
    try:
        result = await provider.transcribe(data, media, language)
    except ProviderUnavailableError as exc:
        status, code = _PROVIDER_ERRORS.get(exc.reason, (503, "VOICE_UNAVAILABLE"))
        if code == "VOICE_UNAVAILABLE":
            raise _unavailable(exc.reason) from None
        raise DomainError(code, "The recording could not be understood. Try again, or type the message.",
                          details={"reason": exc.reason}, status_code=status) from None
    # The audio is not kept: it is dropped with this request.
    if not result.text.strip():
        raise DomainError("NOTHING_HEARD", "No speech was heard. Try again, or type the message.")
    return TranscriptionOut(
        text=result.text,
        language=result.language,
        language_probability=result.language_probability,
    )
