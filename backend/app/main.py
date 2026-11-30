"""FastAPI application factory.

Run with: uvicorn app.main:create_app --factory
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.api import system
from app.core.clock import utc_now
from app.core.config import Settings, get_settings
from app.core.db import create_db_engine, create_session_factory
from app.core.errors import register_error_handlers
from app.modules.assistant.router import router as assistant_router
from app.modules.customers.router import router as customers_router
from app.modules.ledger.router import router as ledger_router
from app.modules.reports.router import router as reports_router
from app.modules.shops.router import router as shops_router
from app.modules.voice.limits import RateLimiter
from app.modules.voice.router import router as voice_router
from app.providers.registry import build_providers


API_DESCRIPTION = """
Voice-first business assistant API for kirana shops. All money fields are integer paise.

**Shop selection is NOT authentication.** The shop comes from the optional `X-Shop-Id`
request header, and defaults to shop 1. This is a demo-level way to keep shops' data
separate. It does not authenticate the caller or authorize access: any client that can
reach the API can act on any shop. Do not treat this API as a secure multi-tenant service.

Financial writes are two-step: `POST …/preview` (saves nothing), then `POST …` with
`"confirmed": true` and an `idempotency_key`.
"""


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    engine = create_db_engine(settings.database_url)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        yield
        engine.dispose()

    app = FastAPI(
        title="DukaanSaathi API",
        version=__version__,
        description=API_DESCRIPTION,
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = create_session_factory(engine)
    app.state.providers = build_providers(settings)
    # Demo-level, per-process guard on speech-to-text credits (see modules/voice/limits.py).
    app.state.stt_limiter = RateLimiter(settings.voice_stt_requests_per_minute)
    app.state.tts_limiter = RateLimiter(settings.voice_tts_requests_per_minute)
    # Tests replace this to control timestamps and business-day boundaries.
    app.state.clock = utc_now

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    register_error_handlers(app)
    for router in (
        system.router,
        shops_router,
        customers_router,
        ledger_router,
        reports_router,
        assistant_router,
        voice_router,
    ):
        app.include_router(router, prefix="/api")
    return app
