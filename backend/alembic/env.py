from logging.config import fileConfig

from sqlalchemy import engine_from_config
from sqlalchemy import pool

from alembic import context

from app.config.settings import get_settings
from app.database.base import Base

# Import all models so Alembic can discover
# their tables through Base.metadata.
from app.models.account import Account, LoginSession  # noqa: F401
from app.models.analytics import (  # noqa: F401
    Event,
    Experiment,
    Insight,
    Metric,
    Recommendation,
    Session,
    Subscription,
    User,
)

from app.models.product import (  # noqa: F401
    Product,
    ProductFeature,
    ProductSource,
)


from app.models.ingestion import (  # noqa: F401
    IngestionJob,
    ProductEvent,
)

config = context.config

settings = get_settings()

# Use the direct connection for migrations.
# "%" is escaped because Alembic treats it as interpolation.
config.set_main_option(
    "sqlalchemy.url",
    settings.database_url.replace("%", "%%"),
)


if config.config_file_name is not None:
    fileConfig(config.config_file_name)


target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """
    Run migrations in offline mode.
    """

    url = config.get_main_option(
        "sqlalchemy.url"
    )

    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={
            "paramstyle": "named"
        },
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """
    Run migrations in online mode.
    """

    connectable = engine_from_config(
        config.get_section(
            config.config_ini_section,
            {},
        ),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()

