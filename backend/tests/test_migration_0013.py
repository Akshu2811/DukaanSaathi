"""Migration 0013 only adds `shop_name_keys` and claims each existing shop name (oldest first).
No existing row or schema object changes; existing duplicate names are kept, not renamed; the
downgrade drops only the new table."""

from pathlib import Path

from alembic import command
from sqlalchemy import text

from app.core.db import create_db_engine
from tests.conftest import alembic_config, make_settings
from tests.test_migration_0011 import TABLES_0010, _schema

TABLES_0012 = (*TABLES_0010, "users", "sessions")
NOW = "2026-12-01 06:00:00.000000"


def _snapshot(conn) -> dict:  # type: ignore[no-untyped-def]
    return {t: conn.execute(text(f"SELECT * FROM {t} ORDER BY id")).all() for t in TABLES_0012}


def test_upgrade_claims_existing_names_and_keeps_everything(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    config = alembic_config(settings.database_url)
    command.upgrade(config, "0012_round2_same_shop_triggers")
    engine = create_db_engine(settings.database_url)
    with engine.begin() as conn:
        # Shop 1 ("My Shop") exists from 0002. Two older shops already share a name.
        for shop_id, name in ((2, "Lakshmi Stores"), (3, "  lakshmi   STORES"), (4, "Ganesh")):
            conn.execute(text(f"INSERT INTO shops (id, name, created_at) VALUES ({shop_id}, :n, '{NOW}')"), {"n": name})
        before, schema = _snapshot(conn), _schema(conn)
    command.upgrade(config, "0013_shop_name_keys")
    with engine.connect() as conn:
        assert _snapshot(conn) == before  # nothing renamed, nothing deleted
        after = _schema(conn)
        assert set(schema) <= set(after)
        added = {(kind, name) for kind, name, *_ in set(after) - set(schema)}
        assert added == {("table", "shop_name_keys"), ("index", "sqlite_autoindex_shop_name_keys_1"),
                         ("index", "sqlite_autoindex_shop_name_keys_2")}
        claims = conn.execute(text("SELECT name_key, shop_id FROM shop_name_keys ORDER BY shop_id")).all()
        assert claims == [("my shop", 1), ("lakshmi stores", 2), ("ganesh", 4)]  # the oldest of a duplicate
        assert conn.execute(text("PRAGMA foreign_key_check")).all() == []
    command.downgrade(config, "0012_round2_same_shop_triggers")
    with engine.connect() as conn:
        assert _schema(conn) == schema and _snapshot(conn) == before
    engine.dispose()
