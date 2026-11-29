"""Sarvam AI speech-to-text (Saaras) as a SpeechToTextProvider (milestone 2E-1).

Verified against docs.sarvam.ai on 2026-11-29 (docs only; no live call yet):
- POST https://api.sarvam.ai/speech-to-text, multipart/form-data, header `api-subscription-key`;
- fields `file` (required), `model` (`saaras:v4` default and recommended; `saaras:v3` legacy),
  `mode` (`transcribe` default, `translate`, `verbatim`, `translit`, `codemix`) and
  `language_code` (`te-IN`, `hi-IN`, `en-IN`, ...; `unknown` = detect the language);
- WebM, OGG, Opus, MP4/M4A, AAC, WAV, MP3 and more are accepted; the codec is detected;
- at most 30 seconds of audio per request (longer audio needs the batch API, not used here);
- the answer is {request_id, transcript, language_code (nullable), language_probability
  (when the language was detected)}; errors are {"error": {request_id, message, code}}.
  There is no confidence for the words themselves.

The request runs on STT_POOL, its own bounded pool (app/providers/pool.py), so stuck speech
calls never use up the LLM's capacity, and vice versa. The caller waits at most
SARVAM_STT_TIMEOUT_SECONDS. Every failure raises ProviderUnavailableError with a short
`reason`. The API key is sent only in the request header; the audio and the transcript are
never logged, and neither is the provider's error message (only its code).
"""

import json
import logging
import secrets
from typing import Any

from app.core.config import Settings
from app.core.languages import SUPPORTED_LANGUAGES, LanguageCode
from app.providers.base import ProviderUnavailableError, SpeechToTextProvider, Transcript
from app.providers.pool import PoolBusyError, PoolClosedError, ProviderPool
from app.providers.sarvam import MAX_IN_FLIGHT, Transport, _error_code, urllib_transport

logger = logging.getLogger(__name__)

STT_URL = "https://api.sarvam.ai/speech-to-text"
# Speech-to-text's own capacity, independent of the LLM's pool.
STT_POOL = ProviderPool("sarvam-stt", MAX_IN_FLIGHT)

LANGUAGE_CODES: dict[LanguageCode, str] = {lang.code: lang.bcp47 for lang in SUPPORTED_LANGUAGES}
_FROM_CODE: dict[str, LanguageCode] = {bcp47.lower(): code for code, bcp47 in LANGUAGE_CODES.items()}

# File name extension sent with each accepted media type (app/modules/voice/audio.py).
EXTENSIONS = {
    "audio/webm": "webm",
    "audio/ogg": "ogg",
    "audio/mp4": "mp4",
    "audio/x-m4a": "m4a",
    "audio/aac": "aac",
    "audio/mpeg": "mp3",
    "audio/wav": "wav",
}

# HTTP status -> reason. Anything else (5xx, unexpected) is "provider_error".
_STATUS_REASONS = {
    400: "rejected_audio",  # the recording could not be processed (or a bad request)
    401: "auth",
    403: "auth",  # invalid or missing key
    402: "quota",  # out of credits
    422: "rejected_audio",
    429: "rate_limited",
}


def multipart(fields: list[tuple[str, str]], filename: str, media_type: str, data: bytes) -> tuple[bytes, str]:
    """Encode form fields and one file as multipart/form-data (standard library only)."""
    while True:
        boundary = f"dukaansaathi-{secrets.token_hex(16)}"
        if boundary.encode() not in data:  # practically always on the first try
            break
    parts = [
        f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
        for name, value in fields
    ]
    parts.append(
        f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{filename}"\r\n'
        f"Content-Type: {media_type}\r\n\r\n".encode()
        + data
        + b"\r\n"
    )
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def _probability(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value) if 0.0 <= value <= 1.0 else None


def parse_transcript(raw: bytes) -> Transcript:
    """Read a Saaras answer. Raises ValueError (or KeyError / TypeError) if it is malformed."""
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("not an object")
    text = data["transcript"]
    code = data.get("language_code")
    if not isinstance(text, str) or (code is not None and not isinstance(code, str)):
        raise ValueError("unexpected field types")
    language = _FROM_CODE.get(code.lower()) if code else None
    # The probability belongs to the detected language, so it is dropped with it.
    probability = _probability(data.get("language_probability")) if language else None
    return Transcript(text=" ".join(text.split()), language=language, language_probability=probability)


class SarvamSpeechToText(SpeechToTextProvider):
    name = "sarvam"

    def __init__(self, settings: Settings, transport: Transport = urllib_transport) -> None:
        self._key = settings.sarvam_api_key
        self._model = settings.sarvam_stt_model
        self._mode = settings.sarvam_stt_mode
        self._timeout = settings.sarvam_stt_timeout_seconds
        self._transport = transport

    @property
    def available(self) -> bool:
        return bool(self._key)

    async def transcribe(
        self, audio: bytes, mime_type: str, language: LanguageCode | None = None
    ) -> Transcript:
        if not self._key:
            raise ProviderUnavailableError("Sarvam speech recognition is not configured.", reason="not_configured")
        extension = EXTENSIONS.get(mime_type)
        if extension is None:  # the endpoint validates first; this guards other callers
            raise ProviderUnavailableError("This audio format is not supported.", reason="rejected_audio")
        fields = [
            ("model", self._model),
            ("mode", self._mode),
            ("language_code", LANGUAGE_CODES[language] if language else "unknown"),
        ]
        body, content_type = multipart(fields, f"speech.{extension}", mime_type, audio)
        headers = {"Content-Type": content_type, "api-subscription-key": self._key}
        try:
            status, raw = await STT_POOL.run(self._transport, STT_URL, headers, body, self._timeout, timeout=self._timeout)
        except PoolBusyError:
            logger.warning("Sarvam STT skipped: %d calls already in flight", MAX_IN_FLIGHT)
            raise ProviderUnavailableError("Speech recognition is busy.", reason="busy") from None
        except PoolClosedError:
            raise ProviderUnavailableError("Speech recognition is not available.", reason="unavailable") from None
        except TimeoutError:
            logger.warning("Sarvam STT call exceeded the %.1fs deadline", self._timeout)
            raise ProviderUnavailableError("Speech recognition did not respond in time.", reason="timeout") from None
        except Exception as exc:  # network or HTTP protocol errors
            logger.warning("Sarvam STT call failed: %s", type(exc).__name__)
            raise ProviderUnavailableError("Speech recognition could not be reached.", reason="unreachable") from None
        if status != 200:
            reason = _STATUS_REASONS.get(status, "provider_error")
            logger.warning("Sarvam STT returned HTTP %s (%s)", status, _error_code(raw))
            raise ProviderUnavailableError(f"Speech recognition returned HTTP {status}.", reason=reason)
        try:
            return parse_transcript(raw)
        except Exception as exc:  # truncated, malformed or unexpected shapes of any kind
            logger.warning("Sarvam STT response was not usable: %s", type(exc).__name__)
            raise ProviderUnavailableError("Speech recognition returned an unusable answer.", reason="malformed") from None
