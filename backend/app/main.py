"""FastAPI application factory.

Run with: uvicorn app.main:create_app --factory
"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import timedelta

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.api import system
from app.core.clock import utc_now
from app.core.config import Settings, get_settings
from app.core.db import create_db_engine, create_session_factory
from app.core.errors import ERROR_RESPONSES, register_error_handlers
from app.core.origin import OriginCheckMiddleware
from app.modules.assistant.router import router as assistant_router
from app.modules.audit.router import router as audit_router
from app.modules.business_brain.router import router as business_brain_router
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.router import router as auth_router
from app.modules.auth.gate import LoginGate
from app.modules.auth.signup_limit import SignupLimit
from app.modules.auth.throttle import LoginThrottle
from app.modules.customers.router import router as customers_router
from app.modules.expenses.router import router as expenses_router
from app.modules.inventory.router import router as inventory_router
from app.modules.ledger.router import router as ledger_router
from app.modules.memory.router import router as memory_router
from app.modules.performance.router import router as performance_router
from app.modules.products.router import router as products_router
from app.modules.purchases.router import router as purchases_router
from app.modules.reports.router import router as reports_router
from app.modules.shops.router import router as shops_router
from app.modules.smartstock.router import router as smartstock_router
from app.modules.voice.limits import RateLimiter
from app.modules.voice.router import router as voice_router
from app.providers.registry import build_providers

logger = logging.getLogger("dukaansaathi")


def warn_if_cookie_insecure(settings: Settings) -> bool:
    """Development only (production refuses to start, see Settings): say so loudly when the app is
    configured for HTTPS origins but the session cookie may still travel over plain HTTP."""
    if settings.auth_cookie_secure or not any(o.lower().startswith("https://") for o in settings.cors_origin_list):
        return False
    logger.warning(
        "CORS_ORIGINS uses https:// but AUTH_COOKIE_SECURE is false: the session cookie is not "
        "marked Secure. Set AUTH_COOKIE_SECURE=true (and APP_ENV=production) when serving over HTTPS."
    )
    return True


API_DESCRIPTION = """
Voice-first business assistant API for kirana shops. All money fields are integer paise.

**Sign in first.** `POST /api/auth/login` sets an HttpOnly session cookie. Every business
endpoint needs it (401 `NOT_AUTHENTICATED` otherwise) and works only on the signed-in user's
shop. The optional `X-Shop-Id` header must name that same shop (403 `SHOP_ACCESS_DENIED`
otherwise). Shops and owners are created with `scripts/manage_users.py`. `/api/health`,
`/api/capabilities` and `/api/auth/*` are open.

Financial writes are two-step: `POST …/preview` (saves nothing), then `POST …` with
`"confirmed": true` and an `idempotency_key`.

**Errors** always look like `{"error": {"code", "message", "details"}}`. Use `code`. Invalid input is
422 `VALIDATION_ERROR` with `details.errors` = `[{"loc", "type", "msg"}]`; submitted values are never
repeated.
"""


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    warn_if_cookie_insecure(settings)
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
        responses=ERROR_RESPONSES,
    )
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = create_session_factory(engine)
    app.state.providers = build_providers(settings)
    # Demo-level, per-process guard on speech-to-text credits (see modules/voice/limits.py).
    app.state.stt_limiter = RateLimiter(settings.voice_stt_requests_per_minute)
    app.state.tts_limiter = RateLimiter(settings.voice_tts_requests_per_minute)
    # Failed-login lockout per username (in memory, per process; see modules/auth/throttle.py).
    app.state.login_throttle = LoginThrottle(
        settings.auth_max_failed_logins, timedelta(minutes=settings.auth_lockout_minutes)
    )
    # Sign-up: at most this many new shops per hour (in memory, per process; auth/signup_limit.py).
    app.state.signup_limit = SignupLimit(settings.auth_signup_max_per_hour, timedelta(hours=1))
    # Login admission: at most 4 logins hash at once, 64 wait, more get 503 LOGIN_BUSY (gate.py).
    app.state.login_gate = LoginGate(settings.auth_login_concurrency, settings.auth_login_queue)
    # Tests replace this to control timestamps and business-day boundaries.
    app.state.clock = utc_now

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    # Added last, so it runs first: a cross-site write is refused before anything else.
    app.add_middleware(OriginCheckMiddleware, allowed=settings.cors_origin_list)
    register_error_handlers(app)
    for router in (system.router, auth_router):
        app.include_router(router, prefix="/api")
    # Every business router requires a signed-in session, in addition to the ShopId dependency
    # each route already uses (defence in depth; tests/test_authorization.py checks every route).
    for router in (
        shops_router,
        customers_router,
        ledger_router,
        reports_router,
        assistant_router,
        voice_router,
        products_router,
        inventory_router,
        audit_router,
        purchases_router,
        expenses_router,
        smartstock_router,
        business_brain_router,
        memory_router,
        performance_router,
    ):
        app.include_router(router, prefix="/api", dependencies=[Depends(get_current_user)])
    return app
