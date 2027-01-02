"""SQLAlchemy 2.x engine, serverless-safe pooling, and FastAPI session dependency."""

from collections.abc import Generator
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import NullPool

from app.core.config import Settings, get_settings


def _build_engine(settings: Settings) -> Engine:
    database_url = settings.database_url
    engine_kwargs: dict[str, object] = {"pool_pre_ping": True}

    if database_url.startswith("sqlite"):
        engine_kwargs["connect_args"] = {"check_same_thread": False}
    else:
        connect_args: dict[str, object] = {"connect_timeout": 5}
        # Neon / PgBouncer pooled endpoints reject startup `options` parameters
        if "-pooler" not in database_url and not settings.db_use_null_pool:
            connect_args["options"] = f"-c statement_timeout={settings.db_statement_timeout_ms}"
        engine_kwargs["connect_args"] = connect_args

        if settings.db_use_null_pool:
            # Recommended for Vercel Serverless + external PgBouncer / Neon pooled URLs
            engine_kwargs["poolclass"] = NullPool
        else:
            # Bounded pool; tighter limits automatically applied on Vercel Functions
            pool_size = (
                min(settings.db_pool_size, 2)
                if settings.vercel_runtime
                else settings.db_pool_size
            )
            max_overflow = (
                min(settings.db_max_overflow, 3)
                if settings.vercel_runtime
                else settings.db_max_overflow
            )
            engine_kwargs["pool_size"] = pool_size
            engine_kwargs["max_overflow"] = max_overflow
            engine_kwargs["pool_recycle"] = settings.db_pool_recycle_seconds
            engine_kwargs["pool_timeout"] = settings.db_pool_timeout_seconds

    return create_engine(database_url, **engine_kwargs)


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    """Create and cache the SQLAlchemy engine from application settings."""
    return _build_engine(get_settings())


@lru_cache(maxsize=1)
def get_session_factory() -> sessionmaker[Session]:
    """Create and cache the SQLAlchemy session factory."""
    return sessionmaker(
        bind=get_engine(),
        autocommit=False,
        autoflush=False,
        expire_on_commit=False,
    )


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped database session."""
    session_factory = get_session_factory()
    db = session_factory()
    try:
        yield db
    finally:
        db.close()


def dispose_engine() -> None:
    """Dispose the active SQLAlchemy engine and clear cached factories."""
    if get_engine.cache_info().currsize > 0:
        get_engine().dispose()
    get_session_factory.cache_clear()
    get_engine.cache_clear()
