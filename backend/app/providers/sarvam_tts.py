"""Sarvam AI text-to-speech (Bulbul v4 Flash) as a TextToSpeechProvider (2E-2; v4 Flash since 2E-5).

Verified against docs.sarvam.ai on 2026-11-30 (docs only; no live call yet):
- POST https://api.sarvam.ai/text-to-speech, JSON, header `api-subscription-key`;
- required fields `text` (one string, at most 2,500 characters) and `language_code`
  (`en-IN`, `hi-IN`, `te-IN`, ...). The field is `language_code`; the docs do not mention
  `target_language_code`;
- `model` `bulbul:v4-flash` ("latest, recommended for new integrations"; `bulbul:v3` is the
  API's default when omitted). "Both models share the same request format, limits and
  parameters." `speaker`: for v4-flash a persona `<name>_<language>_<style>` (for example
  `aparna_hi_customer`); a speaker of the other model is a 400. `output_audio_codec` (`mp3`
  among others; WAV by default), `speech_sample_rate` (22050 by default for both models),
  `enable_preprocessing` (normalizes numbers and dates; default false);
- the answer is {request_id, audios: [base64 strings]}; errors are
  {"error": {request_id, message, code}} with 400, 403, 422, 429 ("quota exceeded" or a rate
  limit; told apart by the code) and 500.
- Undocumented, so not relied on: the HTTP status of an invalid key (401 or 403), persona
  gender, a recommended te-IN persona, and how Bulbul reads ₹ or digits inside Hindi and
  Telugu text (spoken text is prepared without ₹: app/modules/voice/speech_text.py).

A v4 persona must carry the language it is used for (`_en_`/`_enhi_` for English, `_hi_`/
`_enhi_` for Hindi, `_te_` for Telugu): a mismatch is refused (reason "rejected", no call),
so a misconfigured voice never reads one language with another language's persona.

The request runs on TTS_POOL, its own bounded pool, independent of the LLM's and the
speech-to-text pools. The caller waits at most SARVAM_TTS_TIMEOUT_SECONDS. Every failure
raises ProviderUnavailableError with a short `reason`. The API key is sent only in the
request header. Neither the key, the text, the audio nor the provider's error message is
logged (only its code).
"""

import base64
import binascii
import functools
import json
import logging

from app.core.config import Settings
from app.core.languages import LanguageCode
from app.providers.base import ProviderUnavailableError, SynthesizedSpeech, TextToSpeechProvider
from app.providers.pool import PoolBusyError, PoolClosedError, ProviderPool
from app.providers.sarvam import MAX_IN_FLIGHT, ResponseTooLargeError, Transport, _error_code, urllib_transport
from app.providers.sarvam_speech import LANGUAGE_CODES

logger = logging.getLogger(__name__)

TTS_URL = "https://api.sarvam.ai/text-to-speech"
TTS_POOL = ProviderPool("sarvam-tts", MAX_IN_FLIGHT)  # its own capacity
MAX_TEXT_CHARS = 2500  # Sarvam's REST limit
SAMPLE_RATE = 22050  # the documented default for v3 and v4-flash; no restriction for mp3
# base64 MP3 of a ~600-character reply is well under 1 MB; allow headroom.
MAX_RESPONSE_BYTES = 4_000_000
_TRANSPORT = functools.partial(urllib_transport, max_bytes=MAX_RESPONSE_BYTES)

_AUTH_CODES = {"invalid_api_key_error", "authentication_error"}
_QUOTA_CODES = {"insufficient_quota_error"}
_RATE_CODES = {"rate_limit_exceeded_error"}


def _reason(status: int, code: str) -> str:
    """HTTP status and error code -> a short reason. The code wins where it is specific
    (Sarvam documents 429 for both an exhausted quota and a rate limit)."""
    if code in _AUTH_CODES or status in (401, 403):
        return "auth"
    if code in _QUOTA_CODES or status == 402:
        return "quota"
    if code in _RATE_CODES or status == 429:
        return "rate_limited"
    if status in (400, 422):
        return "rejected"  # the request was refused (for example a wrong speaker setting)
    return "provider_error"


# Language tags a v4 persona may carry for each language (`enhi` = Hindi-English mixed).
_PERSONA_TAGS: dict[LanguageCode, frozenset[str]] = {
    "en": frozenset({"en", "enhi"}),
    "hi": frozenset({"hi", "enhi"}),
    "te": frozenset({"te"}),
}


def persona_fits(model: str, speaker: str, language: LanguageCode) -> bool:
    """A bulbul:v4 persona (`<name>_<language>_<style>`) must be one for this language.
    bulbul:v3 speaker names carry no language, so they are not checked."""
    if not model.startswith("bulbul:v4"):
        return True
    parts = speaker.split("_")
    return len(parts) >= 3 and parts[1] in _PERSONA_TAGS[language]


def looks_like_mp3(audio: bytes) -> bool:
    """An ID3 tag or an MPEG audio frame sync at the start."""
    return audio.startswith(b"ID3") or (len(audio) > 1 and audio[0] == 0xFF and audio[1] & 0xE0 == 0xE0)


def parse_audio(raw: bytes) -> bytes:
    """The MP3 in a Bulbul answer. Raises ValueError (or KeyError / TypeError) if unusable."""
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("not an object")
    audios = data["audios"]
    if not isinstance(audios, list) or len(audios) != 1 or not isinstance(audios[0], str):
        raise ValueError("expected exactly one audio")
    try:
        audio = base64.b64decode(audios[0], validate=True)
    except (binascii.Error, ValueError):
        raise ValueError("invalid base64") from None
    if not audio:
        raise ValueError("empty audio")
    if not looks_like_mp3(audio):
        raise ValueError("not MP3")
    return audio


class SarvamTextToSpeech(TextToSpeechProvider):
    name = "sarvam"

    def __init__(self, settings: Settings, transport: Transport = _TRANSPORT) -> None:
        self._key = settings.sarvam_api_key
        self._model = settings.sarvam_tts_model
        self._speakers: dict[LanguageCode, str] = {
            "en": settings.sarvam_tts_speaker_en,
            "hi": settings.sarvam_tts_speaker_hi,
            "te": settings.sarvam_tts_speaker_te,
        }
        self._preprocessing = settings.sarvam_tts_preprocessing
        self._timeout = settings.sarvam_tts_timeout_seconds
        self._transport = transport

    @property
    def available(self) -> bool:
        return bool(self._key)

    def speaker(self, language: LanguageCode) -> str:
        return self._speakers[language]

    async def synthesize(self, text: str, language: LanguageCode) -> SynthesizedSpeech:
        if not self._key:
            raise ProviderUnavailableError("Sarvam speech output is not configured.", reason="not_configured")
        if language not in self._speakers or not text.strip() or len(text) > MAX_TEXT_CHARS:
            raise ProviderUnavailableError("This text cannot be spoken.", reason="rejected")
        if not persona_fits(self._model, self._speakers[language], language):
            logger.warning("Sarvam TTS speaker for %s does not match the language; not called", language)
            raise ProviderUnavailableError("No voice is configured for this language.", reason="rejected")
        body = json.dumps(
            {
                "text": text,
                "language_code": LANGUAGE_CODES[language],
                "model": self._model,
                "speaker": self._speakers[language],
                "output_audio_codec": "mp3",
                "speech_sample_rate": SAMPLE_RATE,
                "enable_preprocessing": self._preprocessing,
            }
        ).encode()
        headers = {"Content-Type": "application/json", "api-subscription-key": self._key}
        try:
            status, raw = await TTS_POOL.run(self._transport, TTS_URL, headers, body, self._timeout, timeout=self._timeout)
        except PoolBusyError:
            logger.warning("Sarvam TTS skipped: %d calls already in flight", MAX_IN_FLIGHT)
            raise ProviderUnavailableError("Speech output is busy.", reason="busy") from None
        except PoolClosedError:
            raise ProviderUnavailableError("Speech output is not available.", reason="unavailable") from None
        except TimeoutError:
            logger.warning("Sarvam TTS call exceeded the %.1fs deadline", self._timeout)
            raise ProviderUnavailableError("Speech output did not respond in time.", reason="timeout") from None
        except ResponseTooLargeError:
            logger.warning("Sarvam TTS response was larger than %d bytes", MAX_RESPONSE_BYTES)
            raise ProviderUnavailableError("Speech output returned an unusable answer.", reason="malformed") from None
        except Exception as exc:  # network or HTTP protocol errors
            logger.warning("Sarvam TTS call failed: %s", type(exc).__name__)
            raise ProviderUnavailableError("Speech output could not be reached.", reason="unreachable") from None
        if status != 200:
            code = _error_code(raw)
            logger.warning("Sarvam TTS returned HTTP %s (%s)", status, code)
            raise ProviderUnavailableError(f"Speech output returned HTTP {status}.", reason=_reason(status, code))
        try:
            audio = parse_audio(raw)
        except Exception as exc:  # malformed JSON, missing / invalid / empty audio, not MP3
            logger.warning("Sarvam TTS response was not usable: %s", type(exc).__name__)
            raise ProviderUnavailableError("Speech output returned an unusable answer.", reason="malformed") from None
        return SynthesizedSpeech(audio=audio, mime_type="audio/mpeg")
