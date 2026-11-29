from pathlib import Path

from alembic import command
from sqlalchemy import inspect, text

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
