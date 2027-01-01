from __future__ import annotations

from collections.abc import Generator
from functools import lru_cache

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings


@lru_cache
def _engine_for_url(database_url: str) -> Engine:
    connect_args = {}
    if database_url.startswith("postgresql"):
        # Keep timestamptz values normalized to UTC on every connection.
        connect_args["options"] = "-c timezone=utc"
    return create_engine(
        database_url, pool_pre_ping=True, future=True, connect_args=connect_args
    )


def get_engine() -> Engine:
    database_url = get_settings().database_url.get_secret_value()
    return _engine_for_url(database_url)


def build_session_factory(settings: Settings | None = None) -> sessionmaker[Session]:
    settings = settings or get_settings()
    database_url = settings.database_url.get_secret_value()
    engine = _engine_for_url(database_url)
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    session_factory = build_session_factory()
    db = session_factory()
    try:
        yield db
    finally:
        db.close()


def reset_engine_cache() -> None:
    _engine_for_url.cache_clear()
