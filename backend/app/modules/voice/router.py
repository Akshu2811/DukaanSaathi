from typing import Annotated

from fastapi import APIRouter, Query, Request

from app.core.db import DbSession
from app.core.languages import LanguageCode
from app.modules.shops.deps import ShopId
from app.modules.voice import service
from app.modules.voice.audio import ALLOWED_TYPES, MAX_AUDIO_BYTES
from app.modules.voice.schemas import TranscriptionOut

router = APIRouter(tags=["voice"])


@router.post(
    "/voice/transcriptions",
    response_model=TranscriptionOut,
    summary="Transcribe a recording for review (saves nothing)",
    description=(
        "The request body is the raw audio (not a form upload), with its `Content-Type`: one of "
        f"{', '.join(ALLOWED_TYPES)} (parameters such as `;codecs=opus` are allowed). At most "
        f"{MAX_AUDIO_BYTES} bytes; keep recordings under 30 seconds (Sarvam's limit; the server "
        "does not decode audio, so it cannot check the duration). `language` is a hint (te, hi, "
        "en); without it the language is detected. Returns the text for the shopkeeper to "
        "review and send as a normal chat message. Nothing is stored, the assistant is not "
        "called, and no transaction is created."
    ),
)
async def create_transcription(
    request: Request,
    db: DbSession,
    shop_id: ShopId,
    language: Annotated[LanguageCode | None, Query(description="te, hi or en; omit to detect")] = None,
) -> TranscriptionOut:
    # The shop check opened a transaction (and the SQLite write lock); end it before the
    # upload is read and Sarvam is called, so a slow recording never blocks other requests.
    db.rollback()
    return await service.transcribe(
        request.app.state.providers.stt,
        request.app.state.stt_limiter,
        shop_id,
        request.headers.get("content-type"),
        request.headers.get("content-length"),
        request.stream(),
        language,
    )
