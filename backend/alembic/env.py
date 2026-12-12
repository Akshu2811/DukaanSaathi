"""Alembic migration environment."""

from logging.config import fileConfig

from alembic import context

from app.core.config import get_settings
from app.core.db import Base, create_db_engine

# Import every module's models here so autogenerate can see them.
from app.modules.assistant import models as _assistant  # noqa: F401, E402
from app.modules.audit import models as _audit  # noqa: F401, E402
from app.modules.auth import models as _auth  # noqa: F401, E402
from app.modules.customers import models as _customers  # noqa: F401, E402
from app.modules.expenses import models as _expenses  # noqa: F401, E402
from app.modules.inventory import models as _inventory  # noqa: F401, E402
from app.modules.ledger import models as _ledger  # noqa: F401, E402
from app.modules.products import models as _products  # noqa: F401, E402
from app.modules.purchases import models as _purchases  # noqa: F401, E402
from app.modules.sales import models as _sales  # noqa: F401, E402
from app.modules.shops import models as _shops  # noqa: F401, E402

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata


def _database_url() -> str:
    # Tests set sqlalchemy.url explicitly; otherwise use the app's DATABASE_URL.
    return config.get_main_option("sqlalchemy.url") or get_settings().database_url


def run_migrations_offline() -> None:
    context.configure(
        url=_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        render_as_batch=True,  # SQLite needs batch mode for ALTER TABLE.
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_db_engine(_database_url())
    sqlite = engine.dialect.name == "sqlite"
    try:
        with engine.connect() as connection:
            if sqlite:
                # SQLite's table-rebuild procedure (needed to change CHECK constraints, see 0005)
                # drops a table that other tables reference. That only works with foreign keys
                # off, and the PRAGMA is ignored inside a transaction, so it is set on the raw
                # connection before any migration transaction begins. It applies only to this
                # connection, which is closed when migrations finish; the app's engine keeps
                # foreign keys on. A migration that rebuilds a table must run
                # PRAGMA foreign_key_check itself, before its transaction commits (see 0005).
                connection.connection.dbapi_connection.execute("PRAGMA foreign_keys=OFF")  # type: ignore[union-attr]
            context.configure(
                connection=connection,
                target_metadata=target_metadata,
                render_as_batch=True,
            )
            with context.begin_transaction():
                context.run_migrations()
                if sqlite:
                    # A last report only. On SQLite, Alembic has already committed each migration
                    # by now, so this cannot roll anything back; the checks that protect data run
                    # inside the migrations themselves.
                    violations = connection.exec_driver_sql("PRAGMA foreign_key_check").all()
                    if violations:
                        raise RuntimeError(
                            f"Foreign key violations exist after migrating (already committed): {violations}"
                        )
    finally:
        engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
