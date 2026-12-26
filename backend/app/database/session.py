from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.config.settings import get_settings


settings = get_settings()

engine = create_engine(
    settings.database_url_pooled,
    pool_pre_ping=True,
    pool_size=settings.database_pool_size,
    max_overflow=settings.database_max_overflow,
    pool_timeout=settings.database_pool_timeout,
    pool_recycle=settings.database_pool_recycle,
)


@event.listens_for(engine, "connect")
def _use_utc(dbapi_connection, _record):
    """Make NOW() defaults UTC, whatever timezone the server uses."""
    if engine.dialect.name == "mysql":
        with dbapi_connection.cursor() as cursor:
            cursor.execute("SET time_zone = '+00:00'")


SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
)


def get_db():
    db = SessionLocal()

    try:
        yield db
    finally:
        db.close()