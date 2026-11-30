from typing import Annotated

from fastapi import APIRouter, Query, Request, Response
from starlette.concurrency import run_in_threadpool

from app.core.db import DbSession
from app.core.languages import LanguageCode
from app.modules.shops.deps import ShopId
from app.modules.voice import service
from app.modules.voice.audio import ALLOWED_TYPES, MAX_AUDIO_BYTES
from app.modules.voice.schemas import SpeechIn, TranscriptionOut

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


@router.post(
    "/voice/speech",
    response_class=Response,
    responses={200: {"content": {"audio/mpeg": {}}, "description": "MP3 audio of the reply"}},
    summary="Speak a stored assistant reply (MP3, generated on demand, not stored)",
    description=(
        "Body: `{\"turn_id\": <id of an assistant turn of this shop's conversation>}`. Text is never "
        "accepted from the browser: the spoken text is built on the backend from the stored reply "
        "(without evidence brackets or customer codes), in the reply's language. Returns "
        "`audio/mpeg` with `Cache-Control: no-store`. Nothing is stored, and the reply itself is "
        "never changed; if speech fails, the text reply stands as it is."
    ),
)
async def create_speech(body: SpeechIn, request: Request, db: DbSession, shop_id: ShopId) -> Response:
    try:
        # One read of the stored reply, scoped to this shop (in a worker thread: SQLite may
        # wait for its lock). The transaction is ended before Sarvam is called.
        text, language = await run_in_threadpool(service.load_reply, db, shop_id, body.turn_id)
    finally:
        db.rollback()
    speech = await service.speak(
        request.app.state.providers.tts, request.app.state.tts_limiter, shop_id, text, language
    )
    # The provider asks Sarvam for MP3 and checks the audio really is MP3.
    return Response(content=speech.audio, media_type="audio/mpeg", headers={"Cache-Control": "no-store"})
