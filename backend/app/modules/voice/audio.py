"""Upload checks for recorded audio (2E-1). Audio is only ever held in memory.

What is checked: the declared media type (an allowlist of formats Saaras accepts and
browsers record), the size (at most MAX_AUDIO_BYTES, at least MIN_AUDIO_BYTES) and the
first bytes of the file (the container's signature). What is NOT checked: the codec inside
the container and the duration. Both need a decoder, which the backend does not have; the
browser limits recordings to under 30 seconds, and Sarvam rejects audio it cannot read.
"""

from collections.abc import Callable

MAX_AUDIO_BYTES = 2 * 1024 * 1024  # 2 MiB: 30 s of browser audio is roughly 0.1-0.5 MB
MIN_AUDIO_BYTES = 1024  # anything smaller holds no usable speech

# Other names browsers or tools use for the same formats.
_ALIASES = {
    "audio/x-wav": "audio/wav",
    "audio/wave": "audio/wav",
    "audio/vnd.wave": "audio/wav",
    "audio/mp3": "audio/mpeg",
    "audio/m4a": "audio/x-m4a",
}


def _webm(data: bytes) -> bool:
    return data.startswith(b"\x1a\x45\xdf\xa3")  # EBML header (WebM / Matroska)


def _ogg(data: bytes) -> bool:
    return data.startswith(b"OggS")


def _mp4(data: bytes) -> bool:
    return data[4:8] == b"ftyp"  # ISO base media file (MP4 / M4A)


def _wav(data: bytes) -> bool:
    return data.startswith(b"RIFF") and data[8:12] == b"WAVE"


def _mp3(data: bytes) -> bool:
    return data.startswith(b"ID3") or (len(data) > 1 and data[0] == 0xFF and data[1] & 0xE0 == 0xE0)


def _aac(data: bytes) -> bool:
    # ADTS frame sync (12 bits set, layer 00), or an ADIF header.
    return data.startswith(b"ADIF") or (len(data) > 1 and data[0] == 0xFF and data[1] & 0xF6 == 0xF0)


SIGNATURES: dict[str, Callable[[bytes], bool]] = {
    "audio/webm": _webm,
    "audio/ogg": _ogg,
    "audio/mp4": _mp4,
    "audio/x-m4a": _mp4,
    "audio/aac": _aac,
    "audio/mpeg": _mp3,
    "audio/wav": _wav,
}
ALLOWED_TYPES = tuple(SIGNATURES)


def media_type(content_type: str | None) -> str | None:
    """The allowed media type for a Content-Type header ("audio/webm;codecs=opus" ->
    "audio/webm"), or None if it is not allowed."""
    if not content_type:
        return None
    base = content_type.split(";", 1)[0].strip().lower()
    base = _ALIASES.get(base, base)
    return base if base in SIGNATURES else None


def signature_matches(media: str, data: bytes) -> bool:
    return SIGNATURES[media](data)
