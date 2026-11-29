"""Alembic migration environment."""

from logging.config import fileConfig

from alembic import context

from app.core.config import get_settings
from app.core.db import Base, create_db_engine

# Import every module's models here so autogenerate can see them.
from app.modules.assistant import models as _assistant  # noqa: F401, E402
from app.modules.customers import models as _customers  # noqa: F401, E402
from app.modules.ledger import models as _ledger  # noqa: F401, E402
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
    try:
        with engine.connect() as connection:
            context.configure(
                connection=connection,
                target_metadata=target_metadata,
                render_as_batch=True,
            )
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
