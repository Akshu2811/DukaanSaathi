"""Health and capability endpoints."""

from pathlib import Path

from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from fastapi import APIRouter, Request, Response, status
from pydantic import BaseModel
from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError

from app import __version__
from app.core.languages import SUPPORTED_LANGUAGES
from app.providers.registry import Providers

router = APIRouter(tags=["system"])

_ALEMBIC_DIR = Path(__file__).resolve().parents[2] / "alembic"


class DatabaseHealth(BaseModel):
    ok: bool
    revision: str | None
    head_revision: str | None
    migrations_current: bool
    error: str | None = None


class HealthResponse(BaseModel):
    status: str
    app: str
    version: str
    database: DatabaseHealth


class LanguageInfo(BaseModel):
    code: str
    bcp47: str
    english_name: str
    native_name: str


class ProviderInfo(BaseModel):
    kind: str
    requested: str
    active: str
    available: bool
    reason: str | None


class CapabilitiesResponse(BaseModel):
    languages: list[LanguageInfo]
    default_language: str
    typed_input: bool
    providers: list[ProviderInfo]
    # True when sign-up is on (AUTH_SIGNUP_ENABLED), so the app may offer "Create an account".
    signup_enabled: bool = False


def _head_revision() -> str | None:
    return ScriptDirectory(str(_ALEMBIC_DIR)).get_current_head()


def _check_database(engine: Engine) -> DatabaseHealth:
    head = _head_revision()
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
            revision = MigrationContext.configure(connection).get_current_revision()
    except SQLAlchemyError as exc:
        return DatabaseHealth(
            ok=False,
            revision=None,
            head_revision=head,
            migrations_current=False,
            error=exc.__class__.__name__,
        )
    return DatabaseHealth(
        ok=True, revision=revision, head_revision=head, migrations_current=revision == head
    )


@router.get("/health", response_model=HealthResponse)
def health(request: Request, response: Response) -> HealthResponse:
    database = _check_database(request.app.state.engine)
    healthy = database.ok and database.migrations_current
    if not healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthResponse(
        status="ok" if healthy else "degraded",
        app="DukaanSaathi",
        version=__version__,
        database=database,
    )


@router.get("/capabilities", response_model=CapabilitiesResponse)
def capabilities(request: Request) -> CapabilitiesResponse:
    providers: Providers = request.app.state.providers
    return CapabilitiesResponse(
        languages=[
            LanguageInfo(
                code=lang.code,
                bcp47=lang.bcp47,
                english_name=lang.english_name,
                native_name=lang.native_name,
            )
            for lang in SUPPORTED_LANGUAGES
        ],
        default_language=request.app.state.settings.default_language,
        typed_input=True,
        signup_enabled=request.app.state.settings.auth_signup_enabled,
        providers=[
            ProviderInfo(
                kind=s.kind,
                requested=s.requested,
                active=s.active,
                available=s.available,
                reason=s.reason,
            )
            for s in providers.statuses
        ],
    )
