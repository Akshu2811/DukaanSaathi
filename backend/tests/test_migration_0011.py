"""Migration 0011 only adds `users` and `sessions`: every row of an existing 0010 database survives
unchanged with every existing schema object, and a downgrade is refused once a user exists."""

from datetime import UTC, datetime
from pathlib import Path

import pytest
from alembic import command
from sqlalchemy import text

from app.core.db import create_db_engine, create_session_factory
from app.modules.auth import service
from tests.conftest import alembic_config, make_settings
from tests.test_migration_0007 import _seed_0006
from tests.test_migration_0009 import _expense
from tests.test_migration_0010 import TABLES_0009

TABLES_0010 = (*TABLES_0009, "pending_expenses")


def _snapshot(conn) -> dict:  # type: ignore[no-untyped-def]
    return {t: conn.execute(text(f"SELECT * FROM {t} ORDER BY id")).all() for t in TABLES_0010}


def _schema(conn) -> list:  # type: ignore[no-untyped-def]
    return conn.execute(text("SELECT type, name, tbl_name, sql FROM sqlite_master ORDER BY type, name")).all()


def test_upgrade_from_0010_keeps_every_row_and_every_schema_object(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    config = alembic_config(settings.database_url)
    command.upgrade(config, "0010_pending_expenses")
    engine = create_db_engine(settings.database_url)
    with engine.begin() as conn:
        _seed_0006(conn)
        _expense(conn)
        before, schema = _snapshot(conn), _schema(conn)
    command.upgrade(config, "0011_users_sessions")
    with engine.connect() as conn:
        assert _snapshot(conn) == before
        after = _schema(conn)
        assert set(schema) <= set(after)  # nothing removed or altered
        added = {(kind, name) for kind, name, *_ in set(after) - set(schema)}
        assert added == {
            ("table", "users"), ("table", "sessions"), ("index", "ix_sessions_user_id"),
            ("index", "sqlite_autoindex_users_1"), ("index", "sqlite_autoindex_sessions_1"),
        }
        assert conn.execute(text("PRAGMA foreign_key_check")).all() == []
    engine.dispose()


def test_downgrade_is_refused_once_a_user_exists(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    config = alembic_config(settings.database_url)
    command.upgrade(config, "0011_users_sessions")
    command.downgrade(config, "0010_pending_expenses")  # empty: allowed
    command.upgrade(config, "0011_users_sessions")
    engine = create_db_engine(settings.database_url)
    with create_session_factory(engine)() as db:
        service.create_user(db, shop_id=1, username="ramesh", password="chai-and-biscuits",
                            now=datetime(2026, 11, 28, 6, 0, tzinfo=UTC), scrypt_n=2**10)
    engine.dispose()
    with pytest.raises(RuntimeError, match="Refusing to downgrade 0011"):
        command.downgrade(config, "0010_pending_expenses")
