from pathlib import Path

import pytest
from alembic import command
from pydantic import ValidationError
from sqlalchemy import inspect, text

from app.core.config import Settings
from app.core.db import create_db_engine
from tests.conftest import alembic_config, make_settings


def test_blank_api_key_is_treated_as_missing(tmp_path: Path) -> None:
    assert make_settings(tmp_path, sarvam_api_key="   ").sarvam_api_key is None


def test_placeholder_api_key_is_treated_as_missing(tmp_path: Path) -> None:
    assert make_settings(tmp_path, sarvam_api_key="paste_your_sarvam_api_key_here").sarvam_api_key is None
    assert make_settings(tmp_path, sarvam_api_key="sk_real_looking").sarvam_api_key == "sk_real_looking"


def test_sarvam_model_defaults_to_sarvam_105b(tmp_path: Path) -> None:
    assert make_settings(tmp_path).sarvam_llm_model == "sarvam-105b"


def test_cors_origins_are_comma_separated(tmp_path: Path) -> None:
    settings = make_settings(tmp_path, cors_origins="http://a.test, http://b.test ,")
    assert settings.cors_origin_list == ["http://a.test", "http://b.test"]


def test_sqlite_pragmas_enabled(tmp_path: Path) -> None:
    engine = create_db_engine(make_settings(tmp_path).database_url)
    with engine.connect() as connection:
        assert connection.execute(text("PRAGMA foreign_keys")).scalar() == 1
        assert connection.execute(text("PRAGMA journal_mode")).scalar() == "wal"
    engine.dispose()


def test_sqlite_directory_is_created(tmp_path: Path) -> None:
    url = f"sqlite:///{(tmp_path / 'nested' / 'dir' / 'app.db').as_posix()}"
    create_db_engine(url).dispose()
    assert (tmp_path / "nested" / "dir").is_dir()


def test_migrations_upgrade_and_downgrade(tmp_path: Path) -> None:
    url = make_settings(tmp_path).database_url
    config = alembic_config(url)
    command.upgrade(config, "head")
    engine = create_db_engine(url)
    assert "alembic_version" in inspect(engine).get_table_names()
    command.downgrade(config, "base")
    with engine.connect() as connection:
        assert connection.execute(text("SELECT count(*) FROM alembic_version")).scalar() == 0
    engine.dispose()


# Sarvam model allowlist (Round 3 Module 4 final pass): only the models the ZDR confirmation lists.

ALLOWED = {"llm": "sarvam-105b", "stt": "saaras:v4", "tts": "bulbul:v4-flash"}


def test_every_provider_on_sarvam_with_the_covered_models_starts(tmp_path: Path) -> None:
    # The shape of the current working .env: all three providers on Sarvam, the LLM model named
    # explicitly, the speech models left at their defaults.
    settings = make_settings(tmp_path, llm_provider="sarvam", stt_provider="sarvam", tts_provider="Sarvam ",
                             sarvam_llm_model="sarvam-105b")
    assert (settings.sarvam_llm_model, settings.sarvam_stt_model, settings.sarvam_tts_model) == tuple(ALLOWED.values())


@pytest.mark.parametrize("kind", ["llm", "stt", "tts"])
@pytest.mark.parametrize("model", ["sarvam-m", "saaras:v3", "bulbul:v3", "Sarvam-105B", " saaras:v4", "bulbul:v4", ""])
def test_a_provider_on_sarvam_with_any_other_model_refuses_to_start(tmp_path: Path, kind: str, model: str) -> None:
    if model == ALLOWED[kind]:
        return
    with pytest.raises(ValidationError) as refused:
        make_settings(tmp_path, **{f"{kind}_provider": "sarvam", f"sarvam_{kind}_model": model},
                      sarvam_api_key="sk-must-not-leak-123")
    message = str(refused.value)
    assert f"{kind.upper()}_PROVIDER=sarvam requires SARVAM_{kind.upper()}_MODEL={ALLOWED[kind]}" in message
    assert "sk-must-not-leak-123" not in message  # a refused startup never prints the key


def test_the_allowlist_also_applies_to_environment_variables(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TTS_PROVIDER", "sarvam")
    monkeypatch.setenv("SARVAM_TTS_MODEL", "bulbul:v3")
    with pytest.raises(ValidationError, match="SARVAM_TTS_MODEL=bulbul:v4-flash"):
        Settings(_env_file=None)  # type: ignore[call-arg]
    monkeypatch.setenv("SARVAM_TTS_MODEL", "bulbul:v4-flash")
    assert Settings(_env_file=None).sarvam_tts_model == "bulbul:v4-flash"  # type: ignore[call-arg]


@pytest.mark.parametrize("kind", ["llm", "stt", "tts"])
def test_a_mock_provider_ignores_the_model_setting(tmp_path: Path, kind: str) -> None:
    # Nothing is sent to Sarvam, so nothing is checked (the provider tests build Sarvam clients
    # directly with other models while the providers are set to mock).
    settings = make_settings(tmp_path, **{f"{kind}_provider": "mock", f"sarvam_{kind}_model": "anything-else"})
    assert getattr(settings, f"sarvam_{kind}_model") == "anything-else"
