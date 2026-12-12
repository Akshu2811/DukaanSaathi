from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.main import create_app
from tests.api import TOKENS, sign_in

BACKEND_DIR = Path(__file__).resolve().parents[1]


def make_settings(tmp_path: Path, **overrides: object) -> Settings:
    """Settings isolated from any real .env file, using a temporary SQLite database."""
    values: dict[str, object] = {
        "database_url": f"sqlite:///{(tmp_path / 'test.db').as_posix()}",
        "stt_provider": "mock",
        "tts_provider": "mock",
        "llm_provider": "mock",
        "sarvam_api_key": None,
        # A low scrypt cost keeps tests fast; each hash stores its own cost (see auth/passwords.py).
        "auth_scrypt_n": 2**10,
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)  # type: ignore[arg-type]


def alembic_config(database_url: str) -> Config:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", database_url)
    return config


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return make_settings(tmp_path)


@pytest.fixture
def migrated_settings(settings: Settings) -> Settings:
    command.upgrade(alembic_config(settings.database_url), "head")
    return settings


class FakeClock:
    """A settable clock. Default: 2026-11-28 11:30 IST (06:00 UTC)."""

    def __init__(self, now: datetime) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now

    def set(self, iso_utc: str) -> None:
        self.now = datetime.fromisoformat(iso_utc).replace(tzinfo=UTC)


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock(datetime(2026, 11, 28, 6, 0, tzinfo=UTC))


@pytest.fixture
def app(migrated_settings: Settings, clock: FakeClock) -> FastAPI:
    application = create_app(migrated_settings)
    application.state.clock = clock
    return application


@pytest.fixture(autouse=True)
def _forget_sessions() -> Iterator[None]:
    TOKENS.clear()
    yield
    TOKENS.clear()


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    """A client signed in as shop 1's owner (every business endpoint needs a session since
    Round 3 Module 4). Use `anonymous_client` for requests with no session."""
    with TestClient(app) as test_client:
        sign_in(test_client, 1)
        yield test_client


@pytest.fixture
def anonymous_client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def db(app: FastAPI) -> Iterator[Session]:
    """A direct database session, for checks that bypass the API."""
    with app.state.session_factory() as session:
        yield session
